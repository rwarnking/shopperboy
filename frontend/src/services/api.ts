export interface ApiInfo {
  name: string;
  version: string;
  api: string;
}

export async function getInfo(): Promise<ApiInfo> {
  const response = await fetch("/api/v1/info");
  if (!response.ok) {
    throw new Error(`API request failed with status ${response.status}`);
  }
  return response.json();
}
