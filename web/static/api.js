// Every request the page makes lives here. The rest of the page never calls fetch.
// Requests go to /api/..., which the web server passes on to the backend.

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

// Turn the backend's answer into one sentence a person can act on.
function friendly(status, body) {
  const detail = body && body.detail;
  if (status === 422 && Array.isArray(detail)) {
    const problems = detail.map((e) => `${e.loc[e.loc.length - 1]}: ${e.msg}`);
    return "Please fix: " + problems.join("; ");
  }
  if (typeof detail === "string" && detail !== "Not Found") return detail;
  if (status === 404) return "That item no longer exists. Reload the page.";
  return `Something went wrong (${status}). Please try again.`;
}

async function request(method, path, body) {
  let response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body ? { "content-type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError("Cannot reach the website's server. Check that it is running, then try again.", 0);
  }
  const text = await response.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }
  if (!response.ok) throw new ApiError(friendly(response.status, data), response.status);
  return data;
}

export const listWorkouts = () => request("GET", "/workouts");
export const createWorkout = (w) => request("POST", "/workouts", w);
export const updateWorkout = (id, w) => request("PUT", `/workouts/${id}`, w);
export const deleteWorkout = (id) => request("DELETE", `/workouts/${id}`);
export const findClasses = (text) => request("POST", "/classes/find", { text });
export const bookClass = (id) => request("POST", `/classes/${id}/book`);

export function searchClasses(filters) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value !== "" && value !== null && value !== undefined) params.set(key, value);
  }
  const query = params.toString();
  return request("GET", `/classes/search${query ? "?" + query : ""}`);
}

// Studio locations for the map (a static file of this website, not the backend).
export async function loadStudios() {
  const response = await fetch("studios.json");
  if (!response.ok) throw new ApiError("The studio map could not be loaded.", response.status);
  return response.json();
}
