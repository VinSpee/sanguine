package me.vinspee.sanguine

import android.app.job.JobInfo
import android.app.job.JobParameters
import android.app.job.JobScheduler
import android.app.job.JobService
import android.content.ComponentName
import android.content.Context
import android.provider.Settings.Global
import android.provider.Settings.Secure
import android.provider.Settings.System

/**
 * Starts the app when one of Android's own color settings changes. Android then sends the compositor its own
 * color, in place of a look's numbers.
 *
 * Two jobs take turns. When the process of a running job dies, Android 16 puts the job back in its queue but
 * does not look at the queue, and later changes no longer wake that job. So each one starts the other's watch
 * before it does anything else.
 */
class ColorWatch : JobService() {
    override fun onStartJob(job: JobParameters): Boolean {
        schedule(this, IDS.first { it != job.jobId })
        Engine.settle(this) { jobFinished(job, false) }
        return true
    }

    override fun onStopJob(job: JobParameters) = true

    companion object {
        private val IDS = listOf(1, 2)

        /** Android forgets the jobs at a restart, and [Wake] brings them back. */
        fun keep(context: Context, on: Boolean) {
            val jobs = context.getSystemService(JobScheduler::class.java)
            if (!on) IDS.forEach(jobs::cancel) else if (IDS.all { jobs.getPendingJob(it) == null }) schedule(context, IDS[0])
        }

        private fun schedule(context: Context, id: Int) {
            val job = JobInfo.Builder(id, ComponentName(context, ColorWatch::class.java))
                .setTriggerContentUpdateDelay(0)
                .setTriggerContentMaxDelay(0)
            // Android's own names. A mode such as Do Not Disturb can turn the screen gray by itself.
            val names = listOf(
                "accessibility_display_daltonizer_enabled", "accessibility_display_daltonizer", "accessibility_display_inversion_enabled",
                "night_display_activated", "night_display_color_temperature", "display_white_balance_enabled",
                "reduce_bright_colors_activated", "reduce_bright_colors_level",
            )
            for (uri in names.map(Secure::getUriFor) + System.getUriFor("display_color_mode") + Global.getUriFor("zen_mode")) {
                job.addTriggerContentUri(JobInfo.TriggerContentUri(uri, 0))
            }
            context.getSystemService(JobScheduler::class.java).schedule(job.build())
        }
    }
}
