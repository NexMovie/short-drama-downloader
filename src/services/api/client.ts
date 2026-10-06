// src/services/api/client.ts

/**
 * Base URL for the API.
 * In a production environment, this would come from an environment variable.
 */
/**
 * Base URL for the API, strictly sourced from .env.
 * VITE_ prefix is required for Vite's environment variables.
 */
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8001";

export class ApiClient {
  /**
   * Only the ApiClient should know the full base URL.
   */
  public static getBaseUrl(): string {
    return API_BASE_URL;
  }
  /**
   * Generic request handler for fetch.
   * Handles common headers, base URL concatenation, and error checking.
   */
  private static async request<T>(path: string, options: RequestInit = {}): Promise<T> {
    const url = `${API_BASE_URL}${path.startsWith('/') ? '' : '/'}${path}`;
    
    // Set up default headers
    const headers = new Headers(options.headers || {});
    if (!headers.has('Content-Type') && !(options.body instanceof FormData)) {
      headers.set('Content-Type', 'application/json');
    }

    const requestOptions: RequestInit = {
      ...options,
      headers,
    };

    try {
      const response = await fetch(url, requestOptions);
      
      // Attempt to parse JSON error if response is not ok
      if (!response.ok) {
        let errorMessage = `API Error: ${response.status} ${response.statusText}`;
        try {
          const errorData = await response.json();
          errorMessage = errorData.detail || errorData.message || errorMessage;
        } catch {
          // Fallback to text if JSON parse fails
          const textError = await response.text();
          if (textError) errorMessage = textError;
        }
        throw new Error(errorMessage);
      }

      // Handle 204 No Content
      if (response.status === 204) {
        return {} as T;
      }

      // Use JSON for other responses
      return await response.json();
    } catch (error) {
      if (error instanceof Error) {
        throw error;
      }
      throw new Error("An unexpected network error occurred.");
    }
  }

  /**
   * HTTP Methods
   */
  public static async get<T>(path: string, options?: RequestInit): Promise<T> {
    return this.request<T>(path, { ...options, method: 'GET' });
  }

  public static async post<T>(path: string, data?: any, options?: RequestInit): Promise<T> {
    return this.request<T>(path, {
      ...options, 
      method: 'POST',
      body: data instanceof FormData ? data : JSON.stringify(data),
    });
  }

  public static async patch<T>(path: string, data?: any, options?: RequestInit): Promise<T> {
    return this.request<T>(path, {
      ...options, 
      method: 'PATCH',
      body: data instanceof FormData ? data : JSON.stringify(data),
    });
  }

  public static async delete<T>(path: string, options?: RequestInit): Promise<T> {
    return this.request<T>(path, { ...options, method: 'DELETE' });
  }
}
