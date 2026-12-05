import api from "./api";

export const healthProfileService = {
  getMyProfile: async () => {
    const response = await api.get("/health-profile/me");
    return response.data;
  },

  updateMyProfile: async (profile) => {
    const response = await api.patch("/health-profile/me", profile);
    return response.data;
  },
};
