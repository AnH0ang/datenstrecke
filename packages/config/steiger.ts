import fsd from "@feature-sliced/steiger-plugin";

/** The rules of Feature-Sliced Design, for everything but the route tree that is generated. */
export default [...fsd.configs.recommended, { ignores: ["**/routeTree.gen.ts"] }];
