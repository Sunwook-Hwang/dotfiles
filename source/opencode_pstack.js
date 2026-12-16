// pstack for OpenCode. Upstream's plugin (plugins/pstack/opencode/index.js) has only the OpenCode 2
// entry and parses YAML with Bun, so it fails on OpenCode 1 and on Node builds of OpenCode 2. This
// registers the same skills, subagents and session text on all of them.
import { readFileSync, readdirSync, realpathSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = dirname(realpathSync(fileURLToPath(import.meta.url)));
const root = join(here, "..", ".source", "pstack", "plugins", "pstack");
const skillsDir = join(root, "skills");

// pstack writes `name` and `description` on one line each, plain or in double quotes.
function readMarkdown(path) {
  const [, head, body] = readFileSync(path, "utf8").match(/^---\r?\n([\s\S]*?)\r?\n---(?:\r?\n|$)([\s\S]*)$/);
  const field = (key) => {
    const value = head.match(new RegExp(`^${key}:[ \\t]*(.*)$`, "m"))?.[1].trim();
    return value?.startsWith('"') ? JSON.parse(value) : value;
  };
  return { name: field("name"), description: field("description"), body };
}

function readSkills() {
  return readdirSync(skillsDir, { withFileTypes: true }).filter((entry) => entry.isDirectory()).map((entry) => {
    const path = join(skillsDir, entry.name, "SKILL.md");
    const { name, description, body } = readMarkdown(path);
    return { id: `pstack-${entry.name}`, name, description, path, content: body };
  });
}

function readAgents() {
  return readdirSync(join(root, "agents")).filter((name) => name.endsWith(".md")).map((file) => {
    const { name, description, body } = readMarkdown(join(root, "agents", file));
    return { id: `pstack:${name}`, description, prompt: body };
  });
}

// `/setup-pstack` can turn the session text off.
async function sessionTextSwitch() {
  const { isSessionHookOff, readSheetText } = await import(pathToFileURL(join(root, "lib", "model-sheet.mjs")).href);
  const sheet = join(process.env.XDG_CONFIG_HOME || join(homedir(), ".config"), "opencode", "pstack-models.md");
  return () => !isSessionHookOff(readSheetText(sheet));
}

const readMandate = () => readFileSync(join(root, "hooks", "session-start-opencode.md"), "utf8");

// OpenCode 1 names a skill by its frontmatter, without the `pstack-` prefix upstream adds on 2.
function readMandateV1() {
  return readMandate().replace("with the `pstack-` skill IDs above", "with the skill names above").replace(/`pstack-(?=[a-z])/g, "`");
}

async function server({ client }) {
  const enabled = await sessionTextSwitch();
  const mandate = readMandateV1();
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
      if (!enabled()) return;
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
  const enabled = await sessionTextSwitch();
  const mandate = readMandate();
  const skills = readSkills();
  const agents = readAgents();
  await ctx.skill.transform((editor) => {
    for (const skill of skills) if (!editor.get(skill.id)) editor.add(skill);
  });
  await ctx.session.hook("context", async (event) => {
    const session = await ctx.session.get({ sessionID: event.sessionID });
    if (!session.parentID && enabled()) event.system.push({ type: "text", text: mandate });
  });
  await ctx.agent.transform((editor) => {
    for (const { id, description, prompt } of agents) {
      if (editor.get(id)) continue;
      editor.update(id, (agent) => {
        agent.mode = "subagent";
        agent.description = description;
        agent.system = prompt;
        agent.permissions.push({ action: "question", resource: "*", effect: "deny" });
      });
    }
  });
}

export default { id: "pstack", server, setup };
