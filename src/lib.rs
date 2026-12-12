// The single-executable Linux build links the installer as a Rust static library.
// The standalone installer target remains available for development.
#![cfg(all(feature = "integrated", target_os = "linux"))]
include!("main.rs");
