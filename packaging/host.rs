//! Tsumugi.exe and app\python\TsumugiServer.exe. Each runs Python inside itself, as python.exe does: Python itself is
//! python313.dll. release.sh builds this file twice. With `--cfg windowed` it is Tsumugi.exe, which has no terminal and
//! runs app\python\launcher.py; without, it takes the same arguments as python.exe.
//!
//! It has no standard library, because linking that for Windows needs Microsoft's or MinGW's libraries. This way Rust
//! alone builds it on any system.
#![no_std]
#![no_main]

use core::ffi::{CStr, c_char, c_void};
use core::ptr::null_mut;

const LOAD_WITH_ALTERED_SEARCH_PATH: u32 = 8; // python313.dll finds its own DLLs in its folder
const MB_ICONERROR: u32 = 0x10;
const MB_SETFOREGROUND: u32 = 0x10000;
const PATH_SIZE: usize = 32768; // the longest path Windows has

const PYTHON: &str = if cfg!(windowed) { "app\\python\\python313.dll" } else { "python313.dll" };
const FAILED: &CStr = c"Tsumugi could not load Python. Unpack the whole zip and put its app folder beside this file.";

type Path = [u16; PATH_SIZE];
type Arguments = *mut *const u16;
type PyMain = unsafe extern "C" fn(i32, Arguments) -> i32;

#[link(name = "kernel32", kind = "raw-dylib")]
unsafe extern "system" {
    fn ExitProcess(code: u32) -> !;
    fn GetCommandLineW() -> *const u16;
    fn GetModuleFileNameW(module: *mut c_void, path: *mut u16, size: u32) -> u32;
    fn GetProcAddress(module: *mut c_void, name: *const c_char) -> Option<PyMain>;
    fn LoadLibraryExW(path: *const u16, file: *mut c_void, flags: u32) -> *mut c_void;
    #[cfg(windowed)]
    fn LocalAlloc(flags: u32, size: usize) -> *mut c_void;
}
#[link(name = "shell32", kind = "raw-dylib")]
unsafe extern "system" {
    fn CommandLineToArgvW(line: *const u16, count: *mut i32) -> Arguments;
}
#[link(name = "user32", kind = "raw-dylib")]
unsafe extern "system" {
    fn MessageBoxA(window: *mut c_void, text: *const c_char, title: *const c_char, style: u32) -> i32;
}

/// The full path of a file, given from this program's folder.
fn beside(path: &'static mut Path, name: &str) -> Option<*const u16> {
    let length = unsafe { GetModuleFileNameW(null_mut(), path.as_mut_ptr(), PATH_SIZE as u32) } as usize;
    let folder = path.get(..length)?.iter().rposition(|&c| c == u16::from(b'\\'))? + 1;
    let rest = path.get_mut(folder..=folder + name.len())?;
    for (to, from) in rest.iter_mut().zip(name.bytes().chain([0])) {
        *to = u16::from(from);
    }
    Some(path.as_ptr())
}

/// This program's arguments, with the script to run put before them.
#[cfg(windowed)]
unsafe fn with_script(arguments: Arguments, count: i32) -> Option<(Arguments, i32)> {
    static mut SCRIPT: Path = [0; PATH_SIZE];
    let script = beside(unsafe { &mut *&raw mut SCRIPT }, "app\\python\\launcher.py")?;
    let zeroed = 0x40; // LPTR: the list ends with a null
    let longer = unsafe { LocalAlloc(zeroed, (count as usize + 2) * size_of::<*const u16>()) } as Arguments;
    if longer.is_null() {
        return None;
    }
    for i in 0..count as usize {
        unsafe { *longer.add(if i == 0 { 0 } else { i + 1 }) = *arguments.add(i) };
    }
    unsafe { *longer.add(1) = script };
    Some((longer, count + 1))
}

#[cfg(not(windowed))]
unsafe fn with_script(arguments: Arguments, count: i32) -> Option<(Arguments, i32)> {
    Some((arguments, count))
}

/// Python's exit code; None when Python could not start.
unsafe fn run() -> Option<i32> {
    static mut DLL: Path = [0; PATH_SIZE];
    let dll = beside(unsafe { &mut *&raw mut DLL }, PYTHON)?;
    let python = unsafe { LoadLibraryExW(dll, null_mut(), LOAD_WITH_ALTERED_SEARCH_PATH) };
    if python.is_null() {
        return None;
    }
    let py_main = unsafe { GetProcAddress(python, c"Py_Main".as_ptr()) }?;
    let mut count = 0;
    let arguments = unsafe { CommandLineToArgvW(GetCommandLineW(), &mut count) };
    if arguments.is_null() {
        return None;
    }
    let (arguments, count) = unsafe { with_script(arguments, count) }?;
    Some(unsafe { py_main(count, arguments) })
}

#[unsafe(no_mangle)]
extern "system" fn start() -> ! {
    unsafe {
        let code = run().unwrap_or_else(|| {
            MessageBoxA(null_mut(), FAILED.as_ptr(), c"Tsumugi".as_ptr(), MB_ICONERROR | MB_SETFOREGROUND);
            1
        });
        ExitProcess(code as u32)
    }
}

#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! {
    unsafe { ExitProcess(1) }
}
