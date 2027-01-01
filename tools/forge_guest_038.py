"""Stage Forge guest and chat callbacks on the reviewed native UI 0.3.8 archive.

Usage: python -B tools/forge_guest_038.py <staging> <Mojang libraries> <JDK17> <Forge SRG jars...>
Staging contains the original author JAR, native/<UI JAR> and guest-reviewed.jar
from forge-modern-guest-v2. Only staging/forge038 is written.
"""
from pathlib import Path
import copy, hashlib, json, os, subprocess, sys, tempfile, zipfile
import forge_guest_chat_build as chat

TOOLS = Path(__file__).resolve().parent
STOCK = 'e4steam-forge-mc1.18.2-1.20.2-v0.3.8.jar'
UI = STOCK.replace('.jar', '-lanmc-native-ui.2.jar')
AUTHOR_PIN = '1a4981dbc2f3382f9a3d969e43ebded729edca59dfae3854d6258ae1e5913a45'
UI_PIN = 'b57a8c5b8dd64d11ff49784546ffb486bdb1fb2b9263f1586c3e61537b84e323'
ASM = {'asm':'ed825d10ab1399c8c0cb669e688cf0c8c82629b4c8399b58352b68e92ca10fcb',
       'asm-tree':'3dfb0d5b6a106cd40b5b250e39935fbf2f927f4477546a5369a3ac609cf0506b'}
MANAGER = 'link/e4steam/steam/SteamLobbyManager.class'
GUEST = 'link/e4steam/steam/SteamGuestJoinState.class'
MIRROR = 'link/e4steam/Mirror.class'
NOTICE = 'META-INF/NOTICE-LANMinecraft-native-ui.txt'
RUNTIME = 'link/e4steam/steam/SteamRuntime.class'
CHANGES = {MANAGER, GUEST, MIRROR}
def sha(data):
    return hashlib.sha256(data).hexdigest()
def pin(path, expected):
    if sha(path.read_bytes()) != expected:
        raise ValueError(f'Unexpected input {path}')
    return path
def run(*args):
    return subprocess.check_output(args, encoding='utf8').strip()
def stage(root, libs, jdk, *games):
    author = pin(root/STOCK, AUTHOR_PIN)
    stock = pin(root/'native'/UI, UI_PIN)
    reviewed = pin(root/'guest-reviewed.jar', chat.COMBINED_SHA)
    dest = root/'forge038'
    dest.mkdir(exist_ok=True)
    jar = dest/UI
    asm = [pin(libs/f'org/ow2/asm/{name}/9.10.1/{name}-9.10.1.jar', h) for name,h in ASM.items()]
    java, javac = (jdk/'bin'/(tool+('.exe' if os.name=='nt' else '')) for tool in ['java','javac'])
    if not run(javac, '-version').startswith('javac 17.0.20.1'):
        raise ValueError('Use JDK 17.0.20.1')
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        tmp = Path(tmp)
        cp = os.pathsep.join(map(str, [tmp,*asm]))
        run(javac, '-encoding','UTF-8','-cp',cp,'-d',tmp,TOOLS/'ForgeGuest038.java',TOOLS/'ForgeChatMirror.java')
        with zipfile.ZipFile(stock) as old, zipfile.ZipFile(reviewed) as donor:
            if old.read('link/e4steam/steam/SteamGuestJoinState$Phase.class') != donor.read('link/e4steam/steam/SteamGuestJoinState$Phase.class'):
                raise ValueError('Guest phase enum differs')
            for name, entry in [('Manager', MANAGER), ('Mirror', MIRROR)]:
                (tmp/(name.lower()+'.class')).write_bytes(old.read(entry))
                (tmp/('reviewed'+name+'.class')).write_bytes(donor.read(entry))
            run(java,'-Xverify:all','-cp',cp,'ForgeGuest038',tmp)
            changes = {GUEST:donor.read(GUEST), MANAGER:(tmp/'newManager.class').read_bytes(),
                       MIRROR:(tmp/'newMirror.class').read_bytes()}
            changes[NOTICE] = old.read(NOTICE) + (
                '\nAdditional LANMinecraft guest timeout and optional chat fixes.\n'
                'Source-built donor forge-modern-guest-v2 SHA256: '+chat.COMBINED_SHA+'\n'
                'Additional changed classes: '+', '.join(sorted(CHANGES))+'\n'
                'SteamRuntime and its original close callback ABI are preserved.\n').encode()
            with zipfile.ZipFile(jar,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as out:
                for entry in old.infolist():
                    out.writestr(copy.copy(entry),changes.get(entry.filename,old.read(entry)))
        with zipfile.ZipFile(author) as upstream, zipfile.ZipFile(jar) as result:
            names = set(upstream.namelist())
            if (len(result.namelist()) != len(names)+1 or set(result.namelist()) != names | {NOTICE}
                    or result.testzip() is not None):
                raise ValueError('Archive inventory or CRC mismatch')
            changed = {k for k in names if upstream.read(k) != result.read(k)}
            if changed != CHANGES | {'e4steam.mixins.json','link/e4steam/lan/LanServerSettingsApplier.class',
                                     'link/e4steam/mixin/IntegratedServerLanMixin.class','link/e4steam/mixin/PauseScreenMixin.class'}:
                raise ValueError(changed)
            proof = dict(changedEntries=sorted(changed), addedEntries=[NOTICE],
                unchangedOriginalEntries=len(names)-len(changed), allOtherEntriesByteIdentical=True,
                sourceBuiltClassSha256={k:sha(result.read(k)) for k in sorted(changed) if k.endswith('.class')},
                sha256=sha(jar.read_bytes()), sizeBytes=jar.stat().st_size)
        run(javac, '-encoding','UTF-8','-cp',jar,'-d',tmp,TOOLS/'Guest038Probe.java')
        guest = run(java,'-Xverify:all','-cp',os.pathsep.join(map(str,[tmp,jar])),'link.e4steam.steam.Guest038Probe')
        links = {}
        for game in games:
            h = sha(game.read_bytes())
            version, = [k for k,v in chat.GAME_PINS.items() if v == h]
            symbols = run(java,'-Xverify:all','-cp',cp,'ForgeChatMirror','link',jar,game).splitlines()
            if symbols != chat.CHAT_MEMBERS:
                raise ValueError(symbols)
            links[version] = dict(srgSha256=h,resolvedMembers=symbols)
        if set(links) != set(chat.GAME_PINS):
            raise ValueError('Supply matching SRG JARs')
        receipt = dict(schemaVersion=1,authorSha256=AUTHOR_PIN,uiSha256=UI_PIN,donorSha256=chat.COMBINED_SHA,
                       build=dict(fileName=jar.name,sha256=proof['sha256'],sizeBytes=proof['sizeBytes']),
                       guestProbe=guest,gameLinkage=links,steamRuntimeByteIdentical=True,
                       sourceBuiltClassSha256=proof['sourceBuiltClassSha256'],changedEntries=sorted(changed),
                       gameStarted=False,realPeer=False)
        for path, obj in [(jar.with_suffix('.json'),proof),(dest/'build-receipt.json',receipt)]:
            path.write_text(json.dumps(obj,indent=2)+'\n',encoding='utf8',newline='\n')
        print(guest,sorted(links),proof['sha256'],proof['sizeBytes'])

if __name__=='__main__':
    stage(*map(Path,sys.argv[1:]))
