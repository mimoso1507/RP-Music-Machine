import java.io.File

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// android/VERSION manda en versionName y versionCode.
val appVersion: String = File(rootDir, "VERSION").readText().trim()
val versionParts = appVersion.split(".").map { it.toInt() }
val appVersionCode = versionParts[0] * 10000 + versionParts[1] * 100 + versionParts[2]

android {
    namespace = "com.rpmidistudio.app"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.rpmidistudio.app"
        minSdk = 26
        targetSdk = 35
        versionCode = appVersionCode
        versionName = appVersion
        buildConfigField("String", "APP_VERSION", "\"$appVersion\"")
    }

    // Llave fija: cada versión se instala sobre la anterior.
    signingConfigs {
        create("fixed") {
            storeFile = file("release.keystore")
            storePassword = "rpmidistudio"
            keyAlias = "rpmidistudio"
            keyPassword = "rpmidistudio"
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName("fixed")
        }
        debug {
            signingConfig = signingConfigs.getByName("fixed")
        }
    }

    buildFeatures { buildConfig = true }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
}
