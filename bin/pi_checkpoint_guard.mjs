import { writeFileSync } from "node:fs";

const admitted = Symbol.for("ac.pi-checkpoint.admitted");

export default function checkpointGuard(pi) {
    pi.on("session_start", (_event, ctx) => {
        if (globalThis[admitted]) return;
        const answer = process.env.AC_PI_CHECKPOINT_ACK;
        const matches =
            ctx.model?.provider === process.env.AC_PI_CHECKPOINT_PROVIDER &&
            ctx.model?.id === process.env.AC_PI_CHECKPOINT_MODEL &&
            ctx.sessionManager.getSessionFile() === process.env.AC_PI_CHECKPOINT_SESSION;
        if (!answer) process.exit(78);
        try {
            writeFileSync(answer, matches ? "ready\n" : "mismatch\n", { flag: "wx", mode: 0o600 });
        } catch {
            process.exit(78);
        }
        if (!matches) process.exit(78);
        globalThis[admitted] = true;
    });
}
