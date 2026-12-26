// The host's SDK. A test fills `host` before it calls a component.
export const host = { info: { session: { sessionKey: '' } }, api: {}, navigate: () => {}, notify: () => {} }
export const useAppInfo = () => host.info
export const useAppApi = () => host.api
export const useAppNavigate = () => host.navigate
export const useNavigate = () => host.navigate
export const useAppNotify = () => host.notify
export const useNotify = () => host.notify
export const useApi = () => host.api
