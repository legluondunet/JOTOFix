// The single-executable native build links the installer as a Rust static library.
// The standalone installer target remains available for development.
#![cfg(all(feature = "integrated", any(target_os = "linux", target_os = "windows")))]
include!("main.rs");
