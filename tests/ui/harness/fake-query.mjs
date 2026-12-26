const client = { invalidateQueries: async (filter) => { (window.__invalidated ||= []).push(filter) } }
export const useQueryClient = () => client
