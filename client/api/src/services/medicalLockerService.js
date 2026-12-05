import api from "./api";

export const medicalLockerService = {
  getDocuments: async (params = {}) => {
    const response = await api.get("/medical-locker/documents", { params });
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
};
