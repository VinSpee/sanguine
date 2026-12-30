# The native library finds these by name.
-keep class org.bloodlang.ui.BloodView { native <methods>; }
-keep class me.vinspee.sanguine.Core { native <methods>; }
# Shizuku starts it by name.
-keep class me.vinspee.sanguine.ShellService { <init>(); }
