fn main() {
    let arch = std::env::var("CARGO_CFG_TARGET_ARCH").unwrap_or_default();
    if arch != "wasm32" {
        let mut build = cc::Build::new();
        build.file("../c_core/concordia_core.c")
            .include("../c_core")
            .flag_if_supported("-O2")
            .flag_if_supported("-std=c11")
            .flag_if_supported("-mgeneral-regs-only");
        if arch == "x86_64" {
            build.flag_if_supported("-mno-80387")
                .flag_if_supported("-mno-mmx")
                .flag_if_supported("-mno-sse")
                .flag_if_supported("-mno-sse2");
        }
        build.compile("concordia_c");
        println!("cargo:rerun-if-changed=../c_core/concordia_core.c");
        println!("cargo:rerun-if-changed=../c_core/concordia_core.h");
    }
}
