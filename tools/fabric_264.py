"""Build the Fabric 26.4.1 native LAN profile using JDK 25 and the pinned author jar."""
import argparse, hashlib, json, os, subprocess, zipfile
from pathlib import Path
import native_ui_v2 as ui

SRC = ui.ROOT / "source/fabric-26.4.1"
SHA = "569d037548b06efd11fc67cd2d477fa5bdcff548172a4f98f147521cc57ea247"
FILENAME = "e4steam-fabric-mc26.4-26.4.1-v0.3.10-lanmc-native-ui.2.jar"


def build(original, classpath, output):
    if ui.prior.sha(original.read_bytes()) != SHA:
        raise ValueError("Unrecognized upstream JAR")
    source = json.loads((SRC / "upstream-sources.json").read_bytes())
    output.mkdir(parents=True, exist_ok=True)
    classes = output / "classes"
    classes.mkdir(exist_ok=False)
    sources = sorted(SRC.glob("*.java"))
    digest = hashlib.sha256()
    for file in sources:
        digest.update(file.read_bytes().replace(b"\r\n", b"\n"))
    cp = classpath.read_text(encoding="utf8").strip() + os.pathsep + str(original)
    subprocess.run(["javac", "-proc:none", "--release", "17", "-encoding", "UTF-8",
                    "-cp", cp, "-d", str(classes), *map(str, sources)], check=True)
    config = ui.prior.MIXINS
    with zipfile.ZipFile(original) as z:
        mixins = z.read(config)
        if not ui.prior.REDIRECTS.issubset(json.loads(mixins)["client"]):
            raise ValueError("Review upstream settings redirects")
    built = output / "compiled.jar"
    with zipfile.ZipFile(built, "w") as z:
        z.writestr(config, ui.prior.without_redirects(mixins))
        for file in classes.rglob("*.class"):
            z.write(file, file.relative_to(classes).as_posix())
    provenance = {"fabric264": source["ref"]["sha"], "sourcePatches": [None, {"sha256": digest.hexdigest()}]}
    target = output / FILENAME
    proof = ui.derive(original, built, target, SHA, provenance)
    proof.update(sha256=ui.prior.sha(target.read_bytes()), sizeBytes=target.stat().st_size)
    (output / "proof.json").write_text(json.dumps(proof, indent=2), encoding="utf8")
    print(json.dumps(proof))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("original", "classpath", "output"):
        parser.add_argument(arg, type=Path)
    build(**vars(parser.parse_args()))
