import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { process, validate } from "./starter.js";
const server = new Server({ name: "brand-voice-model", version: "1.0.0" }, { capabilities: { tools: { } } });
server.setRequestHandler("tools/list", async () => ({
  tools: [
    {
      name: "analyze_voice",
      description: "Analyze text for brand voice consistency, tone, formality, and violations",
      inputSchema: {
        type: "object",
        properties: {
          data: {
            type: "object",
            properties: {
              text: { type: "string", description: "Text to analyze" },
              profileName: { type: "string", enum: ["corporate", "startup", "luxury", "friendly"], description: "Brand voice profile" },
              customProfile: { type: "object", description: "Custom profile override" }
            },
            required: ["text"]
          }
        },
        required: ["data"]
      }
    },
    { name: "validate", description: "Validate configuration", inputSchema: { type: "object", properties: { config: { type: "object" } }, required: ["config"] } }
  ]
}));
server.setRequestHandler("tools/call", async (req) => {
  const { name, arguments: args } = req.params;
  if (name === "analyze_voice") return { content: [{ type: "text", text: JSON.stringify(await process(args.data)) }] };
  if (name === "validate") return { content: [{ type: "text", text: JSON.stringify(await validate(args.config)) }] };
  throw new Error("Unknown tool: " + name);
});
export { server };
