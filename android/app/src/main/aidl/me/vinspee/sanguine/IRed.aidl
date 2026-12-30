package me.vinspee.sanguine;

/** The process that shows Darkroom's red for as long as it runs. `RedService` is the other end. */
interface IRed {
    /** Shizuku calls this number to end the process, and the red with it. */
    void destroy() = 16777114;
}
