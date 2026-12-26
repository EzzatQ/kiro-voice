// What the page takes from the dashboard.
import { useAppApi, useAppInfo, useNavigate, useNotify } from '@kirocrew/app-sdk'
import { useQueryClient } from '@tanstack/react-query'

// { api, navigate, notify, info }
export function useHost() {
  return { api: useAppApi(), navigate: useNavigate(), notify: useNotify(), info: useAppInfo() || {} }
}

// [client, error]: the hook throws where the dashboard gives no client.
export function useClientOrError() {
  try { return [useQueryClient(), null] } catch (e) { return [null, e] }
}
