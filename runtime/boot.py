# Starts Ren'Py from a PortMaster runtime with this toolkit's engine modules.
# Usage: python boot.py <renpy-base> [ren'py arguments]
# RENPY_ASTC_DISABLE=1 starts the stock engine.
import importlib.machinery
import importlib.util
import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def engine_version(base):
    """Returns the full Ren'Py version, e.g. 8.1.3.23091805, of the engine in base."""
    fields = {}
    try:
        with open(os.path.join(base, "renpy", "vc_version.py")) as f:
            for line in f:
                if "=" in line:
                    k, v = line.split("=", 1)
                    fields[k.strip()] = v.strip().strip("'\"")
    except OSError:
        return None
    if "version" in fields:
        return fields["version"]
    # Before 8.1 only the build number is recorded.
    vc = fields.get("vc_version")
    if vc and os.path.isdir(os.path.join(HERE, "modules")):
        for name in os.listdir(os.path.join(HERE, "modules")):
            if name.endswith("." + vc):
                return name
    return None


class ModuleOverride(object):

    def __init__(self, modules):
        self.modules = modules

    def find_spec(self, fullname, path=None, target=None):
        filename = self.modules.get(fullname)
        if filename is None:
            return None
        loader = importlib.machinery.ExtensionFileLoader(fullname, filename)
        return importlib.util.spec_from_file_location(fullname, filename, loader=loader)


def install(base):
    if os.environ.get("RENPY_ASTC_DISABLE") == "1":
        print("renpy-astc: disabled by RENPY_ASTC_DISABLE")
        return

    version = engine_version(base)
    module_dir = os.path.join(HERE, "modules", str(version))
    if not os.path.isdir(module_dir):
        print("renpy-astc: no modules for Ren'Py {}, using the stock engine".format(version))
        return

    modules = {}
    for fn in os.listdir(module_dir):
        if fn.endswith(".so"):
            modules[fn[:-3]] = os.path.join(module_dir, fn)

    sys.meta_path.insert(0, ModuleOverride(modules))
    print("renpy-astc: overriding {} for Ren'Py {}".format(", ".join(sorted(modules)), version))


def main():
    base = os.path.abspath(sys.argv[1])
    install(base)
    script = os.path.join(base, "startRENPY.py")
    sys.argv = [script] + sys.argv[2:]
    runpy.run_path(script, run_name="__main__")


if __name__ == "__main__":
    main()
