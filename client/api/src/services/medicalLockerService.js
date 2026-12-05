import api from "./api";

export const medicalLockerService = {
  getDocuments: async (params = {}) => {
    const response = await api.get("/medical-locker/documents", { params });
    return response.data;
  },

  getActivity: async (limit = 50) => {
    const response = await api.get("/medical-locker/activity", {
      params: { limit },
    });
    return response.data;
  },

  uploadDocument: async (formData) => {
    const response = await api.post("/medical-locker/documents", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    return response.data;
  },

  updateDocument: async (documentId, updates) => {
    const response = await api.patch(
      `/medical-locker/documents/${documentId}`,
      updates,
    );
    return response.data;
  },

  getDocumentContent: async (documentId, download = false) => {
    const response = await api.get(
      `/medical-locker/documents/${documentId}/content`,
      { params: { download }, responseType: "blob" },
    );
    return response.data;
  },

  deleteDocument: async (documentId) => {
    await api.delete(`/medical-locker/documents/${documentId}`);
  },

  createShare: async (documentId, shareOptions) => {
    const response = await api.post(
      `/medical-locker/documents/${documentId}/shares`,
      shareOptions,
    );
    return response.data;
  },

  getShares: async (documentId) => {
    const response = await api.get(
      `/medical-locker/documents/${documentId}/shares`,
    );
    return response.data;
  },

  revokeShare: async (documentId, shareId) => {
    await api.delete(
      `/medical-locker/documents/${documentId}/shares/${shareId}`,
    );
  },

  accessSharedDocument: async (token) => {
    const response = await api.post(
      "/medical-locker/shared/access",
      { token },
      { responseType: "blob" },
    );
    return {
      blob: response.data,
      contentType: response.headers["content-type"],
    };
  },
};
