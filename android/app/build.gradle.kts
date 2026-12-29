plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

/** The Mac app's version, from `core/about.blood`. `tools/android-app.sh` passes it in. */
val version = providers.gradleProperty("version").orElse("0.0.0").get()

android {
    namespace = "me.vinspee.sanguine"
    compileSdk = 36

    defaultConfig {
        applicationId = "me.vinspee.sanguine"
        minSdk = 29
        targetSdk = 36
        versionName = version
        versionCode = version.split(".").fold(0) { code, part -> code * 100 + part.toInt() }.coerceAtLeast(1)
        ndk { abiFilters += "arm64-v8a" }
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            // Not a publishing key. Each computer that builds the app has its own.
            signingConfig = signingConfigs.getByName("debug")
            vcsInfo.include = false
        }
    }

    buildFeatures {
        aidl = true
        buildConfig = true
    }

    // BloodView is Java from Blood's own package. `tools/android-app.sh` puts it there.
    sourceSets["main"].java.srcDir("../ui/host/ui/android/java")

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }

    // The font loader reads only assets that are not compressed.
    androidResources { noCompress += "ttf" }
    packaging { resources { excludes += listOf("kotlin/**", "kotlin-tooling-metadata.json", "META-INF/**") } }
    dependenciesInfo { includeInApk = false }
}

dependencies {
    // Its annotations are the only part that needs AndroidX.
    implementation("dev.rikka.shizuku:api:13.1.5") { exclude("androidx.annotation") }
    implementation("dev.rikka.shizuku:provider:13.1.5") { exclude("androidx.annotation") }
}
