use std::path::PathBuf;
use std::process::Command;

fn main() {
    let style = slint_build::CompilerConfiguration::new()
        .with_style("fluent-light".into())
        .embed_resources(slint_build::EmbedResourcesKind::EmbedFiles);
    slint_build::compile_with_config("ui/app.slint", style).expect("the screens compile");

    println!("cargo:rerun-if-changed=assets");
    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("windows") {
        resources();
    }
}

/// Icon, version details and the manifest of the Windows program.
fn resources() {
    let out = PathBuf::from(std::env::var("OUT_DIR").unwrap());
    let here = std::env::var("CARGO_MANIFEST_DIR").unwrap();
    let v = std::env::var("CARGO_PKG_VERSION").unwrap();
    let n = v.replace('.', ",");
    let rc = format!(
        r#"1 ICON "{here}/assets/icon.ico"
1 24 "{here}/assets/app.manifest"
1 VERSIONINFO
FILEVERSION {n},0
PRODUCTVERSION {n},0
BEGIN
 BLOCK "StringFileInfo"
 BEGIN
  BLOCK "040904B0"
  BEGIN
   VALUE "FileDescription", "RT95 Flasher"
   VALUE "ProductName", "RT95 Flasher"
   VALUE "FileVersion", "{v}"
   VALUE "ProductVersion", "{v}"
   VALUE "OriginalFilename", "RT95-Flasher.exe"
  END
 END
 BLOCK "VarFileInfo"
 BEGIN
  VALUE "Translation", 0x409, 1200
 END
END
"#
    )
    .replace('\\', "/");
    let (src, obj) = (out.join("app.rc"), out.join("app.res.o"));
    std::fs::write(&src, rc).unwrap();
    let tool = std::env::var("WINDRES").unwrap_or_else(|_| "x86_64-w64-mingw32-windres".into());
    let ok = Command::new(&tool).arg(&src).arg("-O").arg("coff").arg("-o").arg(&obj).status();
    assert!(ok.is_ok_and(|s| s.success()), "{tool} is needed to add the icon");
    println!("cargo:rustc-link-arg-bins={}", obj.display());
}
