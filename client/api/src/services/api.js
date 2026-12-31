import axios from "axios";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";

const api = axios.create({
  baseURL: API_BASE_URL,
  headers: { "Content-Type": "application/json" },
  timeout: 15000,
});

api.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem("hb_access_token");
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error),
);

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response && error.response.status === 401) {
      localStorage.removeItem("hb_access_token");
      localStorage.removeItem("hb_user_role");
      localStorage.removeItem("hb_user");
      const isLoginRequest = String(error.config?.url || "").includes(
        "/auth/login",
      );
      const currentPath = window.location.pathname;
      if (
        !isLoginRequest &&
        currentPath !== "/login" &&
        currentPath !== "/admin/login"
      ) {
        window.location.href = currentPath.startsWith("/admin")
          ? "/admin/login"
          : "/login";
      }
    }
    return Promise.reject(error);
  },
);

export default api;
