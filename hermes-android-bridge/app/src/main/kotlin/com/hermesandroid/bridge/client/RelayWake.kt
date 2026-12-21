package com.hermesandroid.bridge.client

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.PowerManager
import android.os.SystemClock
import android.util.Log

/**
 * Wakes [RelayClient] while the device is asleep.
 *
 * Coroutine `delay` and OkHttp's ping timer both run on `System.nanoTime()`,
 * which stops while the CPU is suspended. With the screen off a tablet spends
 * almost all of its time suspended, so a 30 s reconnect backoff could take
 * hours of wall-clock time and a half-open socket was never pinged — the
 * session stayed dead until someone woke the screen and tapped Connect.
 *
 * An `ELAPSED_REALTIME_WAKEUP` alarm counts wall time and wakes the CPU. It is
 * inexact (`setAndAllowWhileIdle`, no exact-alarm permission): in deep Doze the
 * platform batches it into the next maintenance window, which is still minutes,
 * not hours. A partial wake lock is held only from the alarm to the end of the
 * dial or probe it triggers, always with a timeout.
 */
internal object RelayWake {

    private const val TAG = "RelayWake"
    internal const val ACTION_WAKE = "com.hermesandroid.bridge.action.RELAY_WAKE"
    private const val WAKE_LOCK_TAG = "hermes:relay"

    private var appContext: Context? = null
    private var wakeLock: PowerManager.WakeLock? = null

    fun init(context: Context) {
        appContext = context.applicationContext
    }

    /** Replaces any pending alarm: there is only ever one relay wake-up. */
    @Synchronized
    fun schedule(delayMs: Long) {
        val ctx = appContext ?: return
        val alarms = ctx.getSystemService(AlarmManager::class.java) ?: return
        alarms.setAndAllowWhileIdle(
            AlarmManager.ELAPSED_REALTIME_WAKEUP,
            SystemClock.elapsedRealtime() + delayMs,
            pendingIntent(ctx),
        )
    }

    /** No wake-ups and no wake lock: the user no longer wants a connection. */
    @Synchronized
    fun cancel() {
        val ctx = appContext ?: return
        ctx.getSystemService(AlarmManager::class.java)?.cancel(pendingIntent(ctx))
        release()
    }

    /** Keep the CPU up for at most [timeoutMs] while a dial or probe completes. */
    @Synchronized
    fun hold(timeoutMs: Long) {
        val ctx = appContext ?: return
        val lock = wakeLock ?: ctx.getSystemService(PowerManager::class.java)
            ?.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, WAKE_LOCK_TAG)
            ?.apply { setReferenceCounted(false) }
            ?.also { wakeLock = it }
            ?: return
        lock.acquire(timeoutMs)
    }

    @Synchronized
    fun release() {
        try {
            wakeLock?.takeIf { it.isHeld }?.release()
        } catch (_: RuntimeException) {
            Log.w(TAG, "Wake lock already released")
        }
    }

    @get:Synchronized
    internal val isHeld: Boolean
        get() = wakeLock?.isHeld == true

    private fun pendingIntent(ctx: Context): PendingIntent = PendingIntent.getBroadcast(
        ctx,
        0,
        Intent(ctx, RelayWakeReceiver::class.java).setAction(ACTION_WAKE),
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
    )
}

/** Delivers [RelayWake] alarms. Not exported: only our own PendingIntent reaches it. */
class RelayWakeReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action == RelayWake.ACTION_WAKE) RelayClient.onWakeAlarm()
    }
}

/**
 * Restarts the process after a reboot or an app update. Starting the process
 * is the point: [com.hermesandroid.bridge.BridgeApplication] auto-connects in
 * `onCreate`, so the call here is the idempotent backstop.
 */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        when (intent.action) {
            Intent.ACTION_BOOT_COMPLETED, Intent.ACTION_MY_PACKAGE_REPLACED -> RelayClient.autoConnect()
        }
    }
}
