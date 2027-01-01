import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.List;
import java.util.Set;
import org.objectweb.asm.*;
import org.objectweb.asm.tree.*;

/** Keep 0.3.8's unregister and addon hooks; adapt the reviewed close handler to its two-argument ABI. */
final class ForgeGuest038 {
    private static final String BRIDGE = "Llink/e4steam/steam/SteamConnectionBridge;";

    private static ClassNode read(Path path) throws Exception {
        var result = new ClassNode();
        new ClassReader(Files.readAllBytes(path)).accept(result, 0);
        require(result.version == Opcodes.V17, "wrong class version");
        return result;
    }

    private static void require(boolean condition, String msg) {
        if (!condition) throw new IllegalStateException(msg);
    }

    private static MethodNode find(ClassNode type, String name, String desc) {
        List<MethodNode> matches = type.methods.stream()
                .filter(m -> m.name.equals(name) && m.desc.equals(desc)).toList();
        require(matches.size() == 1, type.name + "." + name + desc);
        return matches.get(0);
    }

    private static byte[] normalized(MethodNode m) {
        var out = new ClassWriter(0);
        out.visit(Opcodes.V17, Opcodes.ACC_PUBLIC, "Body", null, "java/lang/Object", null);
        m.accept(out);
        return out.toByteArray();
    }

    private static void verifyOthers(ClassNode before, ClassNode after, Set<String> changed) {
        require(before.name.equals(after.name), "class mismatch");
        for (MethodNode m : before.methods) {
            if (!changed.contains(m.name) && !m.name.startsWith("lambda$addMessageIf$")) {
                require(Arrays.equals(normalized(m), normalized(find(after, m.name, m.desc))),
                        "unrelated method changed: " + m.name);
            }
        }
    }

    public static void main(String[] args) throws Exception {
        var base = Path.of(args[0]);
        var stock = read(base.resolve("manager.class"));
        var source = read(base.resolve("reviewedManager.class"));
        var before = read(base.resolve("manager.class"));
        require(stock.name.equals(source.name) && stock.name.equals("link/e4steam/steam/SteamLobbyManager"), "manager identity");
        for (String name : List.of("clientMinecraftJoined", "clientBridgeClosed")) {
            var method = find(source, name, "(" + BRIDGE + ")V");
            if (name.equals("clientBridgeClosed")) {
                // 0.3.8 still supplies a session-wide boolean. The reviewed fix
                // tracks the bridge that logged in, so it never consults that flag.
                require(method.maxLocals == 2, "unexpected locals");
                method.desc = "(" + BRIDGE + "Z)V";
                method.maxLocals = 3;
            }
            var old = find(stock, name, method.desc);
            require(method.access == old.access, "callback visibility changed");
            stock.methods.set(stock.methods.indexOf(old), method);
        }
        var out = new ClassWriter(new ClassReader(Files.readAllBytes(base.resolve("manager.class"))), 0);
        stock.accept(out);
        Path result = base.resolve("newManager.class");
        Files.write(result, out.toByteArray());
        var after = read(result);
        require(after.methods.size() == before.methods.size(), "extra manager member");
        verifyOthers(before, after, Set.of("clientMinecraftJoined","clientBridgeClosed"));
        for (var m : after.methods) {
            if (m.name.equals("clientMinecraftJoined") || m.name.equals("clientBridgeClosed")) {
                require(Arrays.equals(normalized(m), normalized(find(source, m.name, m.desc))), "wrong guest callback");
            }
        }
        ForgeChatMirror.main(new String[]{"merge", base.resolve("mirror.class").toString(),
                base.resolve("reviewedMirror.class").toString(), base.resolve("newMirror.class").toString()});
        verifyOthers(read(base.resolve("mirror.class")), read(base.resolve("newMirror.class")),
                Set.of("addMessageIf", "runChatNotification"));
    }
}
