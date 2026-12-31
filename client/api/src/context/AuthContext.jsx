import React, { createContext, useContext, useState, useEffect } from "react";
import api from "../services/api";
import { clearLockerToken } from "../services/medicalLockerService";

const AuthContext = createContext(null);

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [authError, setAuthError] = useState("");

  useEffect(() => {
    const fetchCurrentUser = async () => {
      const token = localStorage.getItem("hb_access_token");
      if (token) {
        try {
          const cachedUser = JSON.parse(
            localStorage.getItem("hb_user") || "null",
          );
          if (cachedUser) {
            setUser(cachedUser);
            setLoading(false);
          }
        } catch {
          localStorage.removeItem("hb_user");
        }
        try {
          const response = await api.get("/auth/me");
          setUser(response.data);
          localStorage.setItem("hb_user", JSON.stringify(response.data));
        } catch (error) {
          if ([401, 403].includes(error.response?.status)) {
            localStorage.removeItem("hb_access_token");
            localStorage.removeItem("hb_user_role");
            localStorage.removeItem("hb_user");
          } else {
            setAuthError(
              "We couldn't verify your saved sign-in. Check your connection and sign in again.",
            );
          }
          setUser(null);
        }
      }
      setLoading(false);
    };

    fetchCurrentUser();
  }, []);

  const login = async (identifier, password) => {
    const response = await api.post("/auth/login", {
      identifier,
      password,
    });

    const { access_token, user } = response.data;
    localStorage.setItem("hb_access_token", access_token);
    localStorage.setItem("hb_user_role", user.role);
    localStorage.setItem("hb_user", JSON.stringify(user));
    setAuthError("");
    setUser(user);
    return user;
  };

  const register = async (userData) => {
    await api.post("/auth/register", userData);
  };

  const logout = () => {
    clearLockerToken();
    localStorage.removeItem("hb_access_token");
    localStorage.removeItem("hb_user_role");
    localStorage.removeItem("hb_user");
    setUser(null);
    setAuthError("");
  };

  return (
    <AuthContext.Provider
      value={{ user, loading, authError, login, register, logout }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
};
