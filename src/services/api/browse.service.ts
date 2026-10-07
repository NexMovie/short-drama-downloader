import { ApiClient } from "./client";

export interface BrowseItem {
  id: number;
  title: string;
  thumbnail: string;
  episodes?: number;
  url?: string;
  description?: string;
  views?: string;
  likes?: string;
}

export class BrowseService {
  public static async getBrowseList(service: string = "ReelShort", language: string = "English"): Promise<any> {
    return ApiClient.get(`/api/v1/browse?service=${service}&language=${language}`);
  }

  public static async getServices(): Promise<string[]> {
    return ApiClient.get<string[]>("/api/v1/browse/services");
  }

  public static async getLanguages(): Promise<string[]> {
    return ApiClient.get<string[]>("/api/v1/browse/languages");
  }

  public static async getShelfList(url: string, service: string = "ReelShort", page: number = 1): Promise<any> {
    return ApiClient.get(`/api/v1/browse/shelf?url=${encodeURIComponent(url)}&service=${service}&page=${page}`);
  }
}
