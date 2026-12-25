import { useId, type ReactNode } from "react";
import "./card.css";

export type CardProps = {
  /** With a title the card is a named region with a header row. */
  title?: string;
  /** One link or button at the end of the header, for example "Open trends". */
  action?: ReactNode;
  className?: string;
  children: ReactNode;
};

/** The kit card (016 FR-016-06): raised surface, optional header with its title and one link. */
export function Card({ title, action, className, children }: CardProps) {
  const titleId = useId();
  const classes = className ? `ga-card ${className}` : "ga-card";
  if (!title) return <div className={classes}>{children}</div>;
  return (
    <section className={classes} aria-labelledby={titleId}>
      <div className="ga-card__head">
        <h2 id={titleId} className="ga-card__title">
          {title}
        </h2>
        {action ? <div className="ga-card__action">{action}</div> : null}
      </div>
      {children}
    </section>
  );
}
