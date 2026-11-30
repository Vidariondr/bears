const BASE_URL = '/api'

export type ModuleStatus = {
  module: string
  status: string
}

export async function getModuleStatus(apiPath: string): Promise<ModuleStatus> {
  const response = await fetch(`${BASE_URL}/${apiPath}/status`)
  if (!response.ok) {
    throw new Error(`request to ${apiPath} failed: ${response.status}`)
  }
  return response.json()
}
