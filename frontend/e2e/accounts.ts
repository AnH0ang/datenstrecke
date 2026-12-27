/** The first administrator, as docker-compose.e2e.yml sets it. */
export const ADMIN = { email: "admin@example.com", password: "only-for-e2e-tests" };
/** Sees the sample project, but no rows of it, and changes nothing. */
export const VIEWER = { email: "viewer@example.com", password: "only-for-e2e-tests" };

/** Where the setup keeps the session of each account. */
export const ADMIN_STATE = "e2e/.state/admin.json";
export const VIEWER_STATE = "e2e/.state/viewer.json";
