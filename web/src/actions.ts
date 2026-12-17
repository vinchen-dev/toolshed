import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useState } from "react";
import { useNavigate } from "react-router";
import { type ActionAnswer, postForm } from "./api";
import type { Notice } from "./kit";

/** What an action shows when the dashboard gave no answer it could read (stopped, or restarting). */
export const NOT_ANSWERING = "The dashboard is not answering.";

/**
 * Run an action: post its form to `/api/ui` + the address, keep its notice or error to show once, open the
 * address it names, and refetch every page, since an action can change any of them.
 */
export function useAction(): {
  notice: Notice | null;
  run: (address: string, fields?: URLSearchParams) => Promise<ActionAnswer>;
} {
  const client = useQueryClient();
  const navigate = useNavigate();
  const [notice, setNotice] = useState<Notice | null>(null);
  const run = useCallback(
    async (address: string, fields: URLSearchParams = new URLSearchParams()) => {
      let answer: ActionAnswer;
      try {
        answer = await postForm(address, fields);
      } catch {
        answer = { error: NOT_ANSWERING };
      }
      if (answer.location) navigate(answer.location);
      const text = answer.error ?? answer.notice;
      setNotice(text ? { text, error: answer.error !== undefined } : null);
      await client.invalidateQueries();
      return answer;
    },
    [client, navigate],
  );
  return { notice, run };
}
