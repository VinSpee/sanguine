# The native library finds these by name.
-keep class org.bloodlang.ui.BloodView { native <methods>; }
-keep class me.vinspee.sanguine.Core { native <methods>; }
# Shizuku starts these by name.
-keep class me.vinspee.sanguine.ShellService { <init>(); }
-keep class me.vinspee.sanguine.RedService { <init>(android.content.Context); }
