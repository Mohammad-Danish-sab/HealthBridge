import api from "./api";

export const whatsappService = {
  getStatus: async () => (await api.get("/whatsapp/status")).data,
  startVerification: async (phone) =>
    (await api.post("/whatsapp/verification/start", { phone })).data,
  resendVerification: async () =>
    (await api.post("/whatsapp/verification/resend")).data,
  verify: async (otp) =>
    (await api.post("/whatsapp/verification/verify", { otp })).data,
  getPreferences: async () =>
    (await api.get("/whatsapp/preferences")).data,
  updatePreferences: async (preferences) =>
    (await api.patch("/whatsapp/preferences", preferences)).data,
};
