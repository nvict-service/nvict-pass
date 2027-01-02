import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.plugin.compose")
}

// Buildnummer van GitHub Actions, zodat elke build een hogere versie heeft (ook vereist door Google Play)
val buildNumber = System.getenv("BUILD_NUMBER")?.toIntOrNull() ?: 1
val keystorePath: String? = System.getenv("KEYSTORE_PATH")

android {
    namespace = "nl.nvict.pass"
    compileSdk = 37

    defaultConfig {
        applicationId = "nl.nvict.pass"
        minSdk = 26
        targetSdk = 36
        versionCode = buildNumber
        versionName = "1.4.$buildNumber"
        vectorDrawables.useSupportLibrary = true
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    signingConfigs {
        create("release") {
            if (keystorePath != null) {
                storeFile = file(keystorePath)
                storePassword = System.getenv("KEYSTORE_PASSWORD")
                keyAlias = System.getenv("KEY_ALIAS")
                keyPassword = System.getenv("KEYSTORE_PASSWORD")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            if (keystorePath != null) signingConfig = signingConfigs.getByName("release")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    packaging {
        resources {
            excludes += listOf("/META-INF/{AL2.0,LGPL2.1}", "/META-INF/DEPENDENCIES")
        }
    }

    testOptions {
        unitTests.isReturnDefaultValues = true
        unitTests.isIncludeAndroidResources = true
        // Schermafbeeldingen: gradlew :app:testDebugUnitTest --tests '*ScreenshotTest*' -PshotDir=<map> -PshotLang=nl
        unitTests.all {
            it.systemProperty("nvict.shotDir", (project.findProperty("shotDir") as String?).orEmpty())
            it.systemProperty("nvict.shotLang", (project.findProperty("shotLang") as String?) ?: "nl")
        }
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_17)
    }
}

dependencies {
    val composeBom = platform("androidx.compose:compose-bom:2026.06.01")
    implementation(composeBom)
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")

    implementation("androidx.core:core-ktx:1.19.0")
    implementation("androidx.activity:activity-compose:1.13.0")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.11.0")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.11.0")
    implementation("androidx.lifecycle:lifecycle-process:2.11.0")
    // biometric 1.1.0 trekt fragment 1.2.5 mee. Die oude FragmentActivity weigert de verzoekcodes
    // van de bestandskiezer (ActivityResult-API): "Can only use lower 16 bits for requestCode".
    implementation("androidx.fragment:fragment-ktx:1.8.5")
    implementation("androidx.biometric:biometric:1.1.0")
    // Passkeys: NVict Pass als passkey-provider (Credential Manager, Android 14+)
    implementation("androidx.credentials:credentials:1.5.0")

    // KeePass (KDBX) lezen en schrijven (MIT)
    implementation("app.keemobile:kotpass:0.13.0")
    implementation("com.squareup.okio:okio:3.15.0")
    // QR-code van een item maken (Apache-2.0); alleen het rekenwerk, de camera wordt niet gebruikt
    implementation("com.google.zxing:core:3.5.3")

    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.11.0")

    testImplementation("junit:junit:4.13.2")
    // echte org.json in de unittests (anders geeft de Android-stub lege waarden)
    testImplementation("org.json:json:20240303")
    // Schermafbeeldingen voor Google Play (ScreenshotTest): de echte schermen, getekend zonder telefoon
    testImplementation("org.robolectric:robolectric:4.16.1")
    testImplementation("androidx.test.ext:junit:1.2.1")
    testImplementation(composeBom)
    testImplementation("androidx.compose.ui:ui-test-junit4")
    debugImplementation("androidx.compose.ui:ui-test-manifest")
}
