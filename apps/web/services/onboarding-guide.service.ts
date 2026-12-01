/**
 * Dronolab: public onboarding guide (backend: apps/api/plane/app/views/page/onboarding_guide.py).
 */

import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TOnboardingGuide = {
  name: string;
  description_html: string;
  updated_at: string;
};

export class OnboardingGuideService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async retrieve(): Promise<TOnboardingGuide> {
    return this.get("/api/onboarding-guide/")
      .then((response) => response?.data)
      .catch((error) => {
        throw { status: error?.response?.status };
      });
  }

  getAssetSrc(assetId: string): string {
    return `${API_BASE_URL}/api/onboarding-guide/assets/${assetId}/`;
  }
}
