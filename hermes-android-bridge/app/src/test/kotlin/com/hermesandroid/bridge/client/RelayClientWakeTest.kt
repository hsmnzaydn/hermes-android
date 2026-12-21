package com.hermesandroid.bridge.client

import android.app.AlarmManager
import android.os.Looper
import android.os.SystemClock
import com.hermesandroid.bridge.auth.PairingManager
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.delay
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import java.util.concurrent.CountDownLatch
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit

/**
 * The sleep-proof half of the relay connection: while the screen is off the
 * CPU is suspended, uptime-based timers (coroutine delay, OkHttp pings) stop,
 * and only [RelayWake]'s wall-clock alarm runs. These tests drive that alarm
 * by hand, with the backoff coroutine parked to stand in for a sleeping CPU.
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [33])
class RelayClientWakeTest {

    private lateinit var server: MockWebServer
    private lateinit var code: String
    private val never = CompletableDeferred<Unit>()

    private val alarms: AlarmManager
        get() = RuntimeEnvironment.getApplication().getSystemService(AlarmManager::class.java)

    @Before
    fun setUp() {
        server = MockWebServer().apply { start() }
        RelayClient.onStatusChanged = null
        RelayClient.disconnect()
        resetPairingManager()
        PairingManager.init(RuntimeEnvironment.getApplication())
        code = PairingManager.getCode()
        RelayClient.init(RuntimeEnvironment.getApplication())
        // Asleep: the backoff coroutine never wakes up on its own.
        RelayClient.backoffDelay = { never.await() }
        RelayClient.keepaliveAckTimeoutMs = 300L
    }

    @After
    fun tearDown() {
        RelayClient.disconnect()
        never.complete(Unit)
        RelayClient.backoffDelay = { delay(it) }
        RelayClient.keepaliveAckTimeoutMs = 10_000L
        resetPairingManager()
        runCatching { server.shutdown() }
    }

    private fun resetPairingManager() {
        for (name in listOf("cachedCode", "prefs")) {
            val field = PairingManager::class.java.getDeclaredField(name)
            field.isAccessible = true
            field.set(PairingManager, null)
        }
    }

    private class Peer(private val ack: Boolean = false) : WebSocketListener() {
        val opened = CountDownLatch(1)
        val messages = LinkedBlockingQueue<String>()

        override fun onOpen(webSocket: WebSocket, response: Response) {
            opened.countDown()
        }

        override fun onMessage(webSocket: WebSocket, text: String) {
            messages.add(text)
            if (ack && text.contains("\"keepalive\"")) webSocket.send("""{"type":"keepalive_ack"}""")
        }

        override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
            webSocket.close(1000, null)
        }

        fun awaitOpen() = opened.await(10, TimeUnit.SECONDS)
    }

    private fun upgrade(peer: Peer, keepalive: Boolean = true) = MockResponse()
        .apply { if (keepalive) addHeader(RelayClient.KEEPALIVE_HEADER, "1") }
        .withWebSocketUpgrade(peer)

    private fun connect() = RelayClient.connect("http://localhost:${server.port}", code)

    private fun awaitCondition(desc: String, timeoutMs: Long = 10_000, condition: () -> Boolean) {
        val deadline = System.currentTimeMillis() + timeoutMs
        while (System.currentTimeMillis() < deadline) {
            shadowOf(Looper.getMainLooper()).idle()
            if (condition()) return
            Thread.sleep(20)
        }
        fail(desc)
    }

    /** Delay until the one relay alarm fires, or null when none is set. */
    private fun alarmInMs(): Long? = shadowOf(alarms).peekNextScheduledAlarm()?.let {
        assertEquals("must wake a sleeping CPU", AlarmManager.ELAPSED_REALTIME_WAKEUP, it.type)
        it.triggerAtMs - SystemClock.elapsedRealtime()
    }

    @Test
    fun `a wake alarm dials the reconnect a sleeping backoff timer never fires`() {
        server.enqueue(MockResponse().setResponseCode(503))
        val peer = Peer()
        server.enqueue(upgrade(peer))

        connect()
        awaitCondition("a failed dial must schedule a wall-clock alarm at its backoff") { alarmInMs() == 1_000L }
        assertTrue("a fast retry keeps the CPU up through its short backoff", RelayWake.isHeld)
        Thread.sleep(300)
        assertEquals("the parked coroutine must not dial by itself", 1, server.requestCount)

        RelayClient.onWakeAlarm()

        assertTrue("the alarm must dial without a Connect tap", peer.awaitOpen())
        awaitCondition("client must be connected after the alarm") { RelayClient.isConnected }
        awaitCondition("an open session swaps the backoff alarm for the keepalive alarm") {
            alarmInMs() == RelayClient.KEEPALIVE_INTERVAL_MS
        }
        assertFalse("the wake lock is dropped once the dial settles", RelayWake.isHeld)

        RelayClient.disconnect()
        assertNull("disconnect leaves no wake-up behind", alarmInMs())
        assertFalse(RelayWake.isHeld)
    }

    @Test
    fun `an unanswered keepalive drops the half-open socket and redials`() {
        val halfOpen = Peer(ack = false)
        val next = Peer(ack = true)
        server.enqueue(upgrade(halfOpen))
        server.enqueue(upgrade(next))
        RelayClient.backoffDelay = {} // awake after the probe: retry promptly

        connect()
        assertTrue(halfOpen.awaitOpen())
        awaitCondition("connected") { RelayClient.isConnected }

        RelayClient.onWakeAlarm()

        assertEquals("""{"type":"keepalive"}""", halfOpen.messages.poll(5, TimeUnit.SECONDS))
        assertTrue("no ack within the deadline must lead to a fresh socket", next.awaitOpen())
        awaitCondition("reconnected on the new socket") { RelayClient.isConnected }
        assertEquals(2, server.requestCount)
    }

    @Test
    fun `an answered keepalive keeps the session and releases the wake lock`() {
        val peer = Peer(ack = true)
        server.enqueue(upgrade(peer))

        connect()
        assertTrue(peer.awaitOpen())
        awaitCondition("connected") { RelayClient.isConnected }

        RelayClient.onWakeAlarm()

        assertEquals("""{"type":"keepalive"}""", peer.messages.poll(5, TimeUnit.SECONDS))
        awaitCondition("the ack releases the wake lock") { !RelayWake.isHeld }
        Thread.sleep(600) // past the ack deadline
        assertTrue("an answered probe must not drop the socket", RelayClient.isConnected)
        assertEquals(1, server.requestCount)
        assertEquals(RelayClient.KEEPALIVE_INTERVAL_MS, alarmInMs())
    }

    @Test
    fun `a relay that does not advertise keepalive is never probed`() {
        val peer = Peer()
        server.enqueue(upgrade(peer, keepalive = false))

        connect()
        assertTrue(peer.awaitOpen())
        awaitCondition("connected") { RelayClient.isConnected }

        RelayClient.onWakeAlarm()

        assertNull("an old relay would log the probe as a malformed frame", peer.messages.poll(500, TimeUnit.MILLISECONDS))
        assertTrue(RelayClient.isConnected)
        assertFalse(RelayWake.isHeld)
    }

    @Test
    fun `a returning network dials a pending reconnect at once`() {
        server.enqueue(MockResponse().setResponseCode(503))
        val peer = Peer()
        server.enqueue(upgrade(peer))

        connect()
        awaitCondition("reconnect scheduled") { alarmInMs() != null && server.requestCount == 1 }
        Thread.sleep(200)

        RelayClient.onNetworkAvailable()

        assertTrue(peer.awaitOpen())
        awaitCondition("connected") { RelayClient.isConnected }
    }
}
