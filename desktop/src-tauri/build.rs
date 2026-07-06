fn main() {
    println!("cargo:rerun-if-env-changed=BROSNAP_MODEL_DOWNLOAD_URL");
    println!("cargo:rerun-if-env-changed=BROSNAP_MODEL_DOWNLOAD_SHA256");
    tauri_build::build()
}
