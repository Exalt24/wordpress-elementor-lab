// LIFESPAN: permanent
import { handle } from "./route.js";

export default {
  async fetch(request, env) {
    return handle(request, env);
  },
};
