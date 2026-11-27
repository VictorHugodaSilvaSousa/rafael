plugins {
    id("com.android.application")
    kotlin("android")
}

android {
    namespace = "com.rafael.mobile"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.rafael.mobile"
        minSdk = 26
        targetSdk = 35
        versionCode = 103
        versionName = "1.3.0"
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
}
