import * as esbuild from "esbuild";
import { startLiveReloadServer } from "./scripts/livereload.ts";
import { reloadPlugin } from "./scripts/reload-plugin.ts";

const watch = Deno.args.includes("--watch");
if (watch) {
  startLiveReloadServer();
}

await Deno.mkdir("dist", { recursive: true });


await Deno.copyFile(
  "manifest.json",
  "dist/manifest.json",
);

const common: esbuild.BuildOptions = {
  bundle: true,
  platform: "browser",
  target: "esnext",
  outdir: "dist",
  sourcemap: true,

  define: {
    __DEV__: JSON.stringify(watch),
  },

  treeShaking: true,
  minifySyntax: !watch,

  plugins: watch ? [reloadPlugin] : [],
};


const configurations: esbuild.BuildOptions[] = [
  {
    ...common,
    entryPoints: ["src/background.ts"],
    format: "esm",
  },
  {
    ...common,
    entryPoints: ["src/content.ts"],
    format: "iife",
  },
];

if (watch) {
  const contexts = await Promise.all(
    configurations.map((config) => esbuild.context(config)),
  );

  await Promise.all(
    contexts.map((context) => context.watch()),
  );

  console.log("Watching for changes...");

  for await (const event of Deno.watchFs("manifest.json")) {
    if (event.kind === "modify") {
      await Deno.copyFile(
        "manifest.json",
        "dist/manifest.json",
      );
    }
  }
} else {
  await Promise.all(
    configurations.map((config) => esbuild.build(config)),
  );

  esbuild.stop();
}