/**
 * Dronolab: shown instead of the workspace form when an account has no workspace to join.
 * Workspace creation is off, so the only way in is an invitation from an admin.
 */

import { Button } from "@makeplane/propel/components/button";
// helpers
import { DRONOLAB_DISCORD_URL } from "@/helpers/dronolab";

type Props = {
  email: string | undefined;
  // where to look for a new invitation; defaults to reloading the current screen
  onCheckAgain?: () => void;
};

export function AskForInvite(props: Props) {
  const { email, onCheckAgain = () => window.location.reload() } = props;

  return (
    <div className="mx-auto flex w-full max-w-md flex-col gap-8">
      <div className="flex flex-col gap-3 text-center">
        <h2 className="text-h4-semibold text-primary">Ask an admin for an invite</h2>
        <p className="text-body-sm-regular text-tertiary">
          Your account is ready, but you aren&apos;t in the Dronolab workspace yet. Ask a club admin to invite
          {email ? (
            <>
              {" "}
              <span className="inline-block max-w-full font-medium break-words text-primary">{email}</span>
            </>
          ) : (
            " your school address"
          )}
          , then come back here to join.
        </p>
        <p className="text-body-sm-regular text-tertiary">
          While you wait, the onboarding guide explains how the club works and how to register.
        </p>
      </div>
      <div className="flex flex-col gap-3">
        <Button
          variant="primary"
          size="lg"
          stretch="full"
          label="Read the onboarding guide"
          nativeButton={false}
          render={<a href="/onboarding-guide">Read the onboarding guide</a>}
        />
        <Button
          variant="secondary"
          size="lg"
          stretch="full"
          label="Ask on Discord"
          nativeButton={false}
          render={
            <a href={DRONOLAB_DISCORD_URL} target="_blank" rel="noopener noreferrer">
              Ask on Discord
            </a>
          }
        />
        <Button variant="ghost" size="lg" stretch="full" label="Check for an invite" onClick={onCheckAgain} />
      </div>
    </div>
  );
}
