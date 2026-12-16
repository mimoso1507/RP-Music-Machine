import java.io.File

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// La versión es la misma de la imagen: el archivo VERSION de la raíz del repositorio manda en versionName y
// versionCode (si el proyecto se abre suelto, sin el repositorio, se usa android/VERSION).
val versionFile = File(rootDir.parentFile, "VERSION").takeIf { it.exists() } ?: File(rootDir, "VERSION")
val appVersion: String = versionFile.readText().trim()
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

    // Llave fija: cada versión se instala sobre la anterior (y la app se puede actualizar sola).
    // La llave NO está en el repositorio: GitHub Actions la escribe desde el secreto ANDROID_KEYSTORE_B64.
    // Sin ese secreto se usa una llave de prueba y esa APK no se publica.
    // En Android Studio (sin llave) se firma con la llave de depuración de la laptop.
    val llave = file(System.getenv("RP_KEYSTORE") ?: "release.keystore")
    signingConfigs {
        create("fixed") {
            storeFile = llave
            storePassword = System.getenv("RP_KEYSTORE_PASS") ?: "rpmidistudio"
            keyAlias = System.getenv("RP_KEY_ALIAS") ?: "rpmidistudio"
            keyPassword = System.getenv("RP_KEY_PASS") ?: "rpmidistudio"
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName(if (llave.exists()) "fixed" else "debug")
        }
        debug {
            if (llave.exists()) signingConfig = signingConfigs.getByName("fixed")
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
