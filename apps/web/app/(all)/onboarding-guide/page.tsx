/**
 * Dronolab: public, read-only onboarding guide.
 * Rendered outside AuthenticationWrapper, so it opens without an account, and it must not call
 * any endpoint that needs one: APIService redirects to sign-in on a 401.
 */

import useSWR from "swr";
// plane imports
import { DocumentEditorWithRef } from "@plane/editor";
import type { TFileHandler, TMentionHandler } from "@plane/editor";
import { Loader } from "@plane/blocks/skeleton";
// hooks
import { useEditorFlagging } from "@/hooks/use-editor-flagging";
// services
import { OnboardingGuideService } from "@/services/onboarding-guide.service";

const guideService = new OnboardingGuideService();

const getAssetSrc = async (path: string) => {
  if (!path) return "";
  return path.startsWith("http") ? path : guideService.getAssetSrc(path);
};

// Read-only: nothing here uploads, deletes or restores files.
const fileHandler: TFileHandler = {
  assetsUploadStatus: {},
  cancel: () => {},
  checkIfAssetExists: async () => true,
  delete: async () => {},
  duplicate: async () => "",
  getAssetDownloadSrc: getAssetSrc,
  getAssetSrc,
  restore: async () => {},
  upload: async () => "",
  validation: { maxFileSize: 0 },
};

// Member names aren't public, so a mention shows as a generic label.
const mentionHandler: TMentionHandler = {
  renderComponent: () => <span className="text-secondary">@member</span>,
  getMentionedEntityDetails: () => ({ display_name: "member" }),
};

export default function OnboardingGuidePage() {
  const { document: flags } = useEditorFlagging({ workspaceSlug: "" });
  const { data, error } = useSWR("ONBOARDING_GUIDE", () => guideService.retrieve(), {
    revalidateOnFocus: false,
    shouldRetryOnError: false,
  });

  return (
    <div className="h-screen w-full overflow-y-auto bg-canvas">
      <header className="sticky top-0 z-10 flex items-center justify-between border-b border-subtle bg-surface-1 px-6 py-3">
        <span className="text-body-sm-semibold text-primary">Dronolab</span>
        <a href="/" className="text-body-sm-medium text-accent-primary hover:underline">
          Sign in
        </a>
      </header>
      <main className="mx-auto w-full max-w-4xl px-6 py-10">
        {error ? (
          <p className="text-center text-body-sm-regular text-secondary">
            {error.status === 404
              ? "The onboarding guide isn't published yet."
              : "The onboarding guide couldn't be loaded. Try again in a moment."}
          </p>
        ) : !data ? (
          <Loader className="space-y-4">
            <Loader.Item width="50%" height="36px" />
            <Loader.Item width="100%" height="22px" />
            <Loader.Item width="80%" height="22px" />
          </Loader>
        ) : (
          <>
            <h1 className="text-h2-semibold text-primary">{data.name}</h1>
            <p className="mt-2 mb-8 text-body-xs-regular text-tertiary">
              Updated {new Date(data.updated_at).toLocaleDateString("en-CA", { dateStyle: "long" })}
            </p>
            <DocumentEditorWithRef
              id="onboarding-guide"
              editable={false}
              value={data.description_html || "<p></p>"}
              disabledExtensions={flags.disabled}
              flaggedExtensions={flags.flagged}
              extendedEditorProps={{}}
              fileHandler={fileHandler}
              getEditorMetaData={() => ({ file_assets: [], user_mentions: [] })}
              mentionHandler={mentionHandler}
              displayConfig={{ fontSize: "large-font", fontStyle: "sans-serif", wideLayout: true }}
              containerClassName="relative border-none p-0 pb-24"
            />
          </>
        )}
      </main>
    </div>
  );
}
