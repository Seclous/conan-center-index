import os

from conan import ConanFile
from conan.errors import ConanInvalidConfiguration
from conan.tools.files import copy, get, load, rmdir, trim_conandata

required_conan_version = ">=2.2"


class RustToolchainConan(ConanFile):
    name = "rust-toolchain"
    package_type = "application"
    description = "Rust compiler, Cargo and the standard libraries of the targets we cross compile to"
    topics = ("rust", "cargo", "rustc", "compiler", "pre-built")
    url = "https://github.com/conan-io/conan-center-index"
    homepage = "https://www.rust-lang.org"
    license = ("MIT", "Apache-2.0")
    settings = "os", "arch"

    @property
    def _archives(self):
        return self.conan_data["sources"][self.version].get(str(self.settings.os), {}).get(str(self.settings.arch))

    @property
    def _unzipped_folder(self):
        return os.path.join(self.build_folder, "unzipped")

    def export(self):
        trim_conandata(self)

    def validate(self):
        if not self._archives:
            raise ConanInvalidConfiguration(
                f"{self.ref} has no prebuilt toolchain for {self.settings.os} {self.settings.arch}")

    def build(self):
        for archive in self._archives:
            get(self, **archive, destination=self._unzipped_folder)

    def package(self):
        # Each archive holds one or more component folders named in its "components" file.
        # Merging them gives the same tree as running the archive's install.sh, without a POSIX shell.
        for archive_dir in os.listdir(self._unzipped_folder):
            archive_path = os.path.join(self._unzipped_folder, archive_dir)
            for component in load(self, os.path.join(archive_path, "components")).split():
                copy(self, "*", src=os.path.join(archive_path, component), dst=self.package_folder,
                     excludes="manifest.in")
            licenses_folder = os.path.join(self.package_folder, "licenses", archive_dir)
            copy(self, "LICENSE-*", src=archive_path, dst=licenses_folder)
            copy(self, "COPYRIGHT", src=archive_path, dst=licenses_folder)
        rmdir(self, os.path.join(self.package_folder, "share"))
        rmdir(self, os.path.join(self.package_folder, "etc"))

    def package_info(self):
        self.cpp_info.includedirs = []
        self.cpp_info.libdirs = []
        self.cpp_info.bindirs = ["bin"]
