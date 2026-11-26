import { Content, Heading, InlineAlert } from '@adobe/react-spectrum';

/** The one way a failure shows: an alert inside the region that failed. A toast is only for a background job. */
export function InlineError({ title, error }: { title: string; error: unknown }) {
  const message = error instanceof Error ? error.message : String(error);
  return (
    <InlineAlert variant="negative">
      <Heading>{title}</Heading>
      <Content>{message}</Content>
    </InlineAlert>
  );
}
