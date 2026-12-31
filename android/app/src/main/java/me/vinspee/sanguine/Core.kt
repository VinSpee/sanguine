package me.vinspee.sanguine

/** Everything Sanguine decides, in Blood. `core/phone_app.blood` has the codes and both messages. */
object Core {
    init {
        System.loadLibrary("sanguine")
    }

    const val WAKE = 0
    const val SHOW = 1
    const val KEEP = 2
    const val TAP = 3
    const val PLACE = 14
    const val FORGET = 15
    const val STARTS = 16
    const val ENDS = 19

    /** The one next thing to do. Null means that Blood stopped on an error of its own. */
    external fun next(code: Int, value: Int, report: ByteArray): ByteArray?
}
