const staffRoles = ["moderator", "admin", "owner"];
const permissions = {
  Overview: staffRoles,
  Database: ["admin", "owner"],
  Features: staffRoles,
  Lore: null,
  Armory: null,
  Playtesting: staffRoles,
  Analytics: staffRoles,
  "Beta keys": ["admin", "owner"],
  Staff: ["owner"],
};
export const tabs = Object.keys(permissions);
export const tabHash = tab => "#" + tab.toLowerCase().replaceAll(" ", "-");

export function canView(tab, role) {
  return permissions[tab] === null || permissions[tab]?.includes(role) === true;
}

export function parseRoute(hash) {
  if (hash === "#sign-in") return { view: "Sign in" };
  if (hash.startsWith("#lore/")) return { view: "Lore", name: hash.slice(6) };
  if (hash.startsWith("#playtesting/")) return { view: "Playtesting", name: hash.slice(13) };
  if (hash.startsWith("#armory/")) return { view: "Armory", name: hash.slice(8).toUpperCase() };
  return { view: tabs.find((tab) => hash === tabHash(tab)) };
}
