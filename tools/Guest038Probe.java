package link.e4steam.steam;

/** Probe the state machine from the candidate JAR, with two independent bridges. */
public final class Guest038Probe {
    private static void check(boolean ok) {
        if (!ok) throw new AssertionError();
    }
    private static SteamGuestJoinState start() {
        var state = new SteamGuestJoinState(10);
        state.waitForConfirmation();
        check(state.claim() && !state.claim() && state.beginConnect(120000));
        return state;
    }
    public static void main(String[] args) {
        Object game = new Object(), status = new Object();
        for (int order = 0; order < 2; order++) {
            var state = start();
            state.bridgeOpened(order == 0 ? game : status);
            state.bridgeOpened(order == 0 ? status : game);
            check(state.connected(game));
            check(!state.connected(status));
            check(!state.bridgeClosed(status) && state.isConnected() && !state.expired(120001));
            check(state.bridgeClosed(game));
        }
        var pending = start();
        pending.bridgeOpened(status);
        check(!pending.bridgeClosed(status) && !pending.connected(status));
        check(pending.expired(120000));
        pending.cancel();
        check(!pending.connected(status) && !pending.isConnected());
        var lost = start();
        lost.bridgeOpened(game);
        lost.loseLobby();
        check(!lost.connected(game));
        System.out.println("PASS both bridge orders, timeout, cancellation and lost lobby");
    }
}
