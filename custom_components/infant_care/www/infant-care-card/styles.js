export default `
:host {
  display: block;
}
.card {
  background: var(--ha-card-background, var(--card-background-color, #fff));
  color: var(--primary-text-color, #212121);
  border-radius: var(--ha-card-border-radius, 12px);
  padding: 16px;
  box-sizing: border-box;
}
.header, .form-actions, .event-actions, .chips {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.header {
  justify-content: space-between;
  margin-bottom: 16px;
}
h2, h3, p {
  margin: 8px 0;
}
button {
  align-items: center;
  background: var(--secondary-background-color, #f5f5f5);
  border: 1px solid var(--divider-color, #d0d0d0);
  border-radius: 8px;
  color: inherit;
  cursor: pointer;
  display: inline-flex;
  font: inherit;
  gap: 8px;
  justify-content: center;
  min-height: 44px;
  padding: 8px 12px;
}
button:hover {
  filter: brightness(0.96);
}
button:disabled {
  cursor: default;
  opacity: 0.5;
}
button[danger] {
  color: var(--error-color, #b00020);
}
button.primary {
  background: var(--primary-color, #03a9f4);
  border-color: var(--primary-color, #03a9f4);
  color: var(--text-primary-color, #fff);
  font-weight: 600;
}
.quick-grid {
  display: grid;
  gap: 10px;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  margin: 12px 0 20px;
}
.quick-grid button {
  font-weight: 600;
  min-height: 64px;
}
.filters {
  display: grid;
  gap: 10px;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  margin: 12px 0;
}
label {
  display: grid;
  gap: 4px;
  font-size: 0.9rem;
}
.required-marker {
  color: var(--error-color, #b00020);
  font-weight: 600;
  margin-left: 4px;
}
input, select, textarea {
  background: var(--card-background-color, #fff);
  border: 1px solid var(--divider-color, #b0b0b0);
  border-radius: 6px;
  box-sizing: border-box;
  color: inherit;
  font: inherit;
  max-width: 100%;
  min-height: 40px;
  padding: 8px;
  width: 100%;
}
textarea {
  min-height: 72px;
  resize: vertical;
}
.chips {
  margin: 10px 0;
}
.chip[aria-pressed="true"] {
  background: var(--primary-color, #03a9f4);
  color: var(--text-primary-color, #fff);
}
.quick-answer, .error, .success {
  border-radius: 8px;
  margin: 12px 0;
  padding: 12px;
}
.quick-answer {
  background: var(--secondary-background-color, #f5f5f5);
}
.error {
  color: var(--error-color, #b00020);
}
.success {
  color: var(--success-color, #237804);
}
.event-dialog {
  background: var(--card-background-color, #fff);
  border: 1px solid var(--divider-color, #d0d0d0);
  border-radius: var(--ha-card-border-radius, 12px);
  box-sizing: border-box;
  color: var(--primary-text-color, #212121);
  max-height: calc(100vh - 32px);
  max-width: 100%;
  padding: 0;
  width: min(560px, calc(100vw - 32px));
}
.event-dialog::backdrop {
  background: rgb(0 0 0 / 50%);
}
.event-form {
  display: grid;
  gap: 12px;
  margin: 0;
  max-height: calc(100vh - 64px);
  overflow-y: auto;
  padding: 20px;
}
.event-form h3 {
  margin-top: 0;
}
.comment-field {
  display: grid;
  gap: 8px;
}
.comment-field summary {
  align-items: center;
  cursor: pointer;
  display: flex;
  gap: 8px;
  min-height: 44px;
}
.timeline {
  list-style: none;
  margin: 0;
  padding: 0;
}
.timeline li {
  border-top: 1px solid var(--divider-color, #e0e0e0);
  display: grid;
  gap: 10px;
  grid-template-columns: auto minmax(0, 1fr) auto;
  padding: 12px 0;
}
.event-body {
  display: grid;
  gap: 4px;
  min-width: 0;
}
.event-body small, .event-body time {
  overflow-wrap: anywhere;
}
.event-actions {
  align-content: start;
}
ha-icon {
  display: inline-block;
  height: 20px;
  width: 20px;
}
@media (max-width: 600px) {
  .quick-grid {
    grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
  }
  .timeline li {
    grid-template-columns: auto minmax(0, 1fr);
  }
  .event-actions {
    grid-column: 1 / -1;
  }
}
`;
