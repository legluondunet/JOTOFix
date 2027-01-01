use std::fs::{self, File};
use std::io::Read;
use std::path::Path;

// Bound reads, including procfs pseudo-files, and tolerate restricted runtimes.
fn read(path: impl AsRef<Path>) -> Option<String> {
    let mut text = String::new();
    File::open(path).ok()?.take(65536).read_to_string(&mut text).ok()?;
    Some(text.trim().to_owned())
}

fn property<'a>(text: &'a str, name: &str) -> Option<&'a str> {
    text.lines().filter_map(|line| line.split_once(':'))
        .find(|(k, _)| k.trim() == name).map(|(_, v)| v.trim())
}

pub(super) fn write() {
    if let Some(info) = read("/etc/os-release").or_else(|| read("/usr/lib/os-release")) {
        if let Some(name) = info.lines().find_map(|s| s.strip_prefix("PRETTY_NAME=")) {
            field!("distribution", name.trim_matches('"'));
        }
    }
    if let Some(kernel) = read("/proc/sys/kernel/osrelease") {
        field!("kernel", kernel);
    }
    if let Some(cpu) = read("/proc/cpuinfo") {
        if let Some(model) = property(&cpu, "model name").or_else(|| property(&cpu, "Hardware")) {
            field!("cpu_model", model);
        }
    }
    if let Some(memory) = read("/proc/meminfo") {
        if let Some(kib) = property(&memory, "MemTotal")
            .and_then(|s| s.strip_suffix(" kB")).and_then(|s| s.trim().parse::<u64>().ok()) {
            field!("memory_total_mib", kib / 1024);
        }
    }
    if let Some(locale) = ["LC_ALL", "LC_MESSAGES", "LANG"].iter().find_map(|name| super::env_label(name)) {
        field!("locale", locale);
    }
    // A framebuffer is not necessarily the current desktop on Wayland or X11.
    if let Some(size) = read("/sys/class/graphics/fb0/virtual_size") {
        field!("framebuffer_size", size.replace(',', "x"));
    }
    if let Ok(cards) = fs::read_dir("/sys/class/drm") {
        for card in cards.flatten() {
            let name = card.file_name();
            let Some(number) = name.to_str().and_then(|n| n.strip_prefix("card"))
                .and_then(|s| s.parse::<u32>().ok()) else { continue };
            let device = card.path().join("device");
            if let Some(model) = read(device.join("product_name")) {
                field!(&format!("gpu_{number}_model"), model);
            }
            if let (Some(vendor), Some(id)) = (read(device.join("vendor")), read(device.join("device"))) {
                field!(&format!("gpu_{number}_pci"), format_args!("{vendor}:{id}"));
            }
            if let Ok(driver) = fs::read_link(device.join("driver")) {
                if let Some(label) = driver.file_name().and_then(|s| s.to_str()) {
                    field!(&format!("gpu_{number}_driver"), label);
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    #[test]
    fn proc_keys_are_exact() {
        let data = "cpu family\t: 25\nmodel\t: 100\nmodel name\t: Example CPU\n";
        assert_eq!(super::property(data, "model name"), Some("Example CPU"));
        assert_eq!(super::property(data, "missing"), None);
    }
}
