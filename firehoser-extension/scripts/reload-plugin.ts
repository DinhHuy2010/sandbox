import type { Plugin } from "esbuild";
import { broadcastReload } from "./livereload.ts";

let timer: ReturnType<typeof setTimeout>;

export const reloadPlugin: Plugin = {
  name: "extension-live-reload",

  setup(build) {
    let initialBuild = true;

    build.onEnd((result) => {
      if (result.errors.length > 0) {
        return;
      }

      if (initialBuild) {
        initialBuild = false;
        return;
      }

      clearTimeout(timer);

      timer = setTimeout(() => {
        broadcastReload();
      }, 300);
    });
  },
};