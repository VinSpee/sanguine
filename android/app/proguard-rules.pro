# The native library finds these by name.
-keep class org.bloodlang.ui.BloodView { native <methods>; }
-keep class me.vinspee.sanguine.Core { native <methods>; }
# Android's shell user starts this one by name.
-keep class me.vinspee.sanguine.Helper { public static void main(java.lang.String[]); }
