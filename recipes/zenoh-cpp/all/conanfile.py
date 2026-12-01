import os

from conan import ConanFile
from conan.tools.build import check_min_cppstd
from conan.tools.files import copy, get
from conan.tools.layout import basic_layout

required_conan_version = ">=2.2"


class ZenohCppConan(ConanFile):
    name = "zenoh-cpp"
    description = "C++ API for Zenoh, a pub/sub/query protocol unifying data in motion, at rest and computations"
    license = ("EPL-2.0", "Apache-2.0")
    url = "https://github.com/conan-io/conan-center-index"
    homepage = "https://github.com/eclipse-zenoh/zenoh-cpp"
    topics = ("zenoh", "pubsub", "networking", "iot", "robotics", "header-only")
    package_type = "header-library"
    settings = "os", "arch", "compiler", "build_type"
    no_copy_source = True

    def layout(self):
        basic_layout(self, src_folder="src")

    def requirements(self):
        # zenoh-cpp only builds against the zenoh-c release with the same version.
        self.requires(f"zenoh-c/{self.version}", transitive_headers=True)

    def package_id(self):
        self.info.clear()

    def validate(self):
        check_min_cppstd(self, 17)

    def source(self):
        get(self, **self.conan_data["sources"][self.version], strip_root=True)

    def package(self):
        copy(self, "LICENSE", src=self.source_folder, dst=os.path.join(self.package_folder, "licenses"))
        copy(self, "*", src=os.path.join(self.source_folder, "include"),
             dst=os.path.join(self.package_folder, "include"))

    def package_info(self):
        self.cpp_info.set_property("cmake_file_name", "zenohcxx")
        self.cpp_info.set_property("cmake_target_name", "zenohcxx::zenohc")
        self.cpp_info.set_property("pkg_config_name", "zenohcxx")
        # Selects the zenoh-c backend in the headers, as upstream's zenohcxx::zenohc target does.
        self.cpp_info.defines = ["ZENOHCXX_ZENOHC"]
        self.cpp_info.bindirs = []
        self.cpp_info.libdirs = []
