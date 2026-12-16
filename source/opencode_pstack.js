// pstack's own OpenCode plugin has only the OpenCode 2 entry (`setup`). This adds the OpenCode 1
// entry (`server`), so one link in ~/.config/opencode/plugins/ serves both versions.
import { readFileSync, readdirSync, realpathSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = dirname(realpathSync(fileURLToPath(import.meta.url)));
const root = join(here, "..", ".source", "pstack", "plugins", "pstack");
const skillsDir = join(root, "skills");
const load = (...path) => import(pathToFileURL(join(root, ...path)).href);

function readAgents() {
  return readdirSync(join(root, "agents")).filter((name) => name.endsWith(".md")).map((name) => {
    const [, head, prompt] = readFileSync(join(root, "agents", name), "utf8").match(/^---\r?\n([\s\S]*?)\r?\n---\r?\n([\s\S]*)$/);
    const field = (key) => head.match(new RegExp(`^${key}:\\s*(.*)$`, "m"))?.[1].replace(/^(["'])(.*)\1$/, "$2");
    return { id: `pstack:${field("name")}`, description: field("description"), prompt };
  });
}

// OpenCode 1 names a skill by its frontmatter, without the `pstack-` prefix upstream adds on 2.
function readMandate() {
  const text = readFileSync(join(root, "hooks", "session-start-opencode.md"), "utf8");
  return text.replace("with the `pstack-` skill IDs above", "with the skill names above").replace(/`pstack-(?=[a-z])/g, "`");
}

async function server({ client }) {
  const { isSessionHookOff, readSheetText } = await load("lib", "model-sheet.mjs");
  const sheet = join(process.env.XDG_CONFIG_HOME || join(homedir(), ".config"), "opencode", "pstack-models.md");
  const mandate = readMandate();
  return {
    config: async (config) => {
      config.skills ??= {};
      config.skills.paths ??= [];
      if (!config.skills.paths.includes(skillsDir)) config.skills.paths.push(skillsDir);
      config.agent ??= {};
      for (const { id, description, prompt } of readAgents()) {
        config.agent[id] ??= { mode: "subagent", description, prompt, permission: { question: "deny" } };
      }
    },
    "experimental.chat.system.transform": async ({ sessionID }, output) => {
      if (isSessionHookOff(readSheetText(sheet))) return;
      if (sessionID) {
        const session = await client.session.get({ path: { id: sessionID } }).catch(() => undefined);
        if (session?.data?.parentID) return;
      }
      // Extend the last system message: some models accept only one.
      const last = output.system.length - 1;
      if (last < 0) output.system.push(mandate);
      else output.system[last] += `\n\n${mandate}`;
    },
  };
}

async function setup(ctx) {
  // Some OpenCode 1 versions also call setup, with a context that has no skills.
  if (typeof ctx?.skill?.transform !== "function") return;
  await (await load("opencode", "index.js")).default.setup(ctx);
}

export default { id: "pstack", server, setup };
