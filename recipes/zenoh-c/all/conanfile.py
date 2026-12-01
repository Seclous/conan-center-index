import os

from conan import ConanFile
from conan.errors import ConanInvalidConfiguration
from conan.tools.cmake import CMake, CMakeToolchain, cmake_layout
from conan.tools.env import Environment
from conan.tools.files import copy, get, rm, rmdir, save
from conan.tools.microsoft import is_msvc, is_msvc_static_runtime

required_conan_version = ">=2.2"

RUST_TOOLCHAIN_VERSION = "1.97.1"
# Only targets with a rust-std archive in rust-toolchain, so other targets fail in validate and not deep inside cargo.
RUST_ARCHS = {
    "Windows": {"x86_64": "x86_64", "x86": "i686", "armv8": "aarch64"},
    "Linux": {"x86_64": "x86_64", "armv8": "aarch64"},
}

# Cargo reads this from CARGO_HOME, so the nested opaque types build started by build.rs sees it too.
CARGO_VENDOR_CONFIG = """\
[source.crates-io]
replace-with = "vendored-sources"

[source."git+https://github.com/eclipse-zenoh/zenoh.git?branch=release/{version}"]
git = "https://github.com/eclipse-zenoh/zenoh.git"
branch = "release/{version}"
replace-with = "vendored-sources"

[source.vendored-sources]
directory = "{vendor_dir}"

[net]
offline = true
"""


class ZenohCConan(ConanFile):
    name = "zenoh-c"
    description = "C API for Zenoh, a pub/sub/query protocol unifying data in motion, at rest and computations"
    license = ("EPL-2.0", "Apache-2.0")
    url = "https://github.com/conan-io/conan-center-index"
    homepage = "https://github.com/eclipse-zenoh/zenoh-c"
    topics = ("zenoh", "pubsub", "networking", "iot", "robotics")
    package_type = "library"
    settings = "os", "arch", "compiler", "build_type"
    options = {"shared": [True, False]}
    default_options = {"shared": False}

    @property
    def _is_musl(self):
        return self.settings.get_safe("compiler.libc") == "musl"

    @property
    def _rust_target(self):
        rust_arch = RUST_ARCHS.get(str(self.settings.os), {}).get(str(self.settings.arch))
        if rust_arch is None:
            return None
        if self.settings.os == "Windows" and is_msvc(self):
            return f"{rust_arch}-pc-windows-msvc"
        if self.settings.os == "Linux":
            linux_abi = "musl" if self._is_musl else "gnu"
            return f"{rust_arch}-unknown-linux-{linux_abi}"
        return None

    def configure(self):
        # Rust builds the library and exposes a C API only.
        self.settings.rm_safe("compiler.cppstd")
        self.settings.rm_safe("compiler.libcxx")
        self.settings.rm_safe("compiler.cstd")

    def layout(self):
        cmake_layout(self, src_folder="src")

    def validate(self):
        if self._rust_target is None:
            raise ConanInvalidConfiguration(
                f"{self.ref} has no Rust target for os={self.settings.os} arch={self.settings.arch} "
                f"compiler={self.settings.compiler}")

    def build_requirements(self):
        self.tool_requires(f"rust-toolchain/{RUST_TOOLCHAIN_VERSION}")

    def source(self):
        sources = self.conan_data["sources"][self.version]
        get(self, **sources["source"], strip_root=True)
        get(self, **sources["cargo-vendor"])

    def generate(self):
        tc = CMakeToolchain(self)
        tc.cache_variables["ZENOHC_CUSTOM_TARGET"] = self._rust_target
        tc.cache_variables["ZENOHC_CARGO_FLAGS"] = "--locked"
        tc.generate()

        cargo_home = os.path.join(self.build_folder, "cargo-home")
        vendor_dir = os.path.join(self.source_folder, "vendor").replace("\\", "/")
        save(self, os.path.join(cargo_home, "config.toml"),
             CARGO_VENDOR_CONFIG.format(version=self.version, vendor_dir=vendor_dir))

        env = Environment()
        env.define_path("CARGO_HOME", cargo_home)
        # Makes CMake and build.rs call cargo as is, without the "+toolchain" argument they add for rustup.
        env.define("CARGO_COMMAND", "cargo")
        target_env_prefix = f"CARGO_TARGET_{self._rust_target.upper().replace('-', '_')}"
        if is_msvc(self) and is_msvc_static_runtime(self):
            env.define(f"{target_env_prefix}_RUSTFLAGS", "-C target-feature=+crt-static")
        if self._is_musl:
            # Rust links musl statically by default and then cannot build the cdylib.
            # Linking libc dynamically lets the consumer decide how musl is linked.
            env.define(f"{target_env_prefix}_RUSTFLAGS", "-C target-feature=-crt-static")
        compilers = self.conf.get("tools.build:compiler_executables", default={}, check_type=dict)
        c_compiler = compilers.get("c") or self.buildenv.vars(self).get("CC")
        if self.settings.os == "Linux" and c_compiler:
            # Rust has no linker of its own on Linux. Use the C compiler of the host profile, which knows the sysroot.
            env.define(f"{target_env_prefix}_LINKER", c_compiler)
            # The C code of crates like ring is built twice, for the target and for build scripts on the build
            # machine. cc-rs falls back to CC for both, so name the target compiler explicitly and keep the
            # build machine on its native compiler.
            env.define(f"CC_{self._rust_target.replace('-', '_')}", c_compiler)
            env.define("HOST_CC", "cc")
        env.vars(self).save_script("zenohc_cargo_env")

    def build(self):
        cmake = CMake(self)
        cmake.configure()
        cmake.build()

    def package(self):
        copy(self, "LICENSE", src=self.source_folder, dst=os.path.join(self.package_folder, "licenses"))
        cmake = CMake(self)
        cmake.install()
        # Upstream installs the shared and the static library side by side. Keep the one that was asked for.
        lib_folder = os.path.join(self.package_folder, "lib")
        if self.options.shared:
            rm(self, "*.a", lib_folder)
            rm(self, "zenohc.lib", lib_folder)
        else:
            rm(self, "*.so*", lib_folder)
            rm(self, "*.dll.*", lib_folder)
            rmdir(self, os.path.join(self.package_folder, "bin"))
        rmdir(self, os.path.join(lib_folder, "cmake"))
        rmdir(self, os.path.join(lib_folder, "pkgconfig"))

    def package_info(self):
        library_kind = "shared" if self.options.shared else "static"
        self.cpp_info.set_property("cmake_file_name", "zenohc")
        self.cpp_info.set_property("cmake_target_name", f"zenohc::{library_kind}")
        self.cpp_info.set_property("cmake_target_aliases", ["zenohc::lib"])
        self.cpp_info.set_property("pkg_config_name", "zenohc")
        if self.options.shared:
            self.cpp_info.libs = ["zenohc.dll"] if is_msvc(self) else ["zenohc"]
            self.cpp_info.defines = ["ZENOHC_DYN_LIB"]
            return
        self.cpp_info.libs = ["zenohc"]
        # Same list as get_required_static_libs() in upstream cmake/helpers.cmake.
        if self.settings.os == "Linux":
            self.cpp_info.system_libs = ["rt", "pthread", "m", "dl"]
        elif self.settings.os == "Windows":
            self.cpp_info.system_libs = ["ws2_32", "crypt32", "secur32", "bcrypt", "ncrypt", "userenv", "ntdll",
                                         "iphlpapi", "runtimeobject"]
