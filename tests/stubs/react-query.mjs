// `query.client` is what useQueryClient gives; null makes it throw, as it does outside of the host's provider.
export const query = { client: { invalidateQueries: async () => {} } }
export const useQueryClient = () => { if (!query.client) throw new Error('No QueryClient set'); return query.client }
