package me.vinspee.sanguine;

/** All that Sanguine does as Android's shell user. `ShellService` is the other end. */
interface IShell {
    /** Gives Sanguine the permission that otherwise takes a computer. */
    void grant() = 1;
    /** Writes a Night Light warmth and shows it at once. */
    void showWarmth(int kelvin) = 2;
    /** How much color the app `app` keeps, or the whole screen when it is null, in percent. `atOnce` is without a fade. */
    void setLevel(@nullable String app, int level, boolean atOnce) = 3;
    /** Writes `peak_refresh_rate` or `min_refresh_rate`, or unsets it when `hz` is null. */
    void setRate(String name, @nullable String hz) = 4;
    /** The names of this phone's settings that have a refresh rate in their name. */
    String[] rateNames() = 5;
    /** Whether this phone can show the red of `RedProcess`. */
    boolean canShowRed() = 6;
    boolean isRed() = 7;
    void showRed() = 8;
    void hideRed() = 9;
    /** Comes back when there is no red any more. */
    void awaitRedEnd() = 10;
}
