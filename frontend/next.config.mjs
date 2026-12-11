const backendPort = Number(process.env.BACKEND_PORT ?? 8000);

if (!Number.isInteger(backendPort) || backendPort < 1 || backendPort > 65535) {
  throw new Error("BACKEND_PORT must be an integer from 1 through 65535.");
}

/** @type {import('next').NextConfig} */
const nextConfig = {
  devIndicators: false,
  agentRules: false,
  experimental: {
    agentUpgrade: false,
    // Allow Whisper and llama-server to use their full inference timeouts in one turn.
    proxyTimeout: 180_000,
  },
  async rewrites() {
    return ["health", "voice", "text", "voice/stream", "conversations", "conversations/:id"].map((route) => ({
      source: `/api/${route}`,
      destination: `http://127.0.0.1:${backendPort}/api/${route}`,
    }));
  },
};

export default nextConfig;
