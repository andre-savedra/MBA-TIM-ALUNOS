import { useAuthStore } from '@/stores/auth'

export function useCapabilities() {
  const auth = useAuthStore()
  return {
    can: (capability: string) => auth.can(capability),
    isAdmin: () => auth.isAdmin,
  }
}
