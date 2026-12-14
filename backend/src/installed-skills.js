import { readActiveSkills } from './extensions.js';

export const name = 'order-chat-installed-skills';
export const inject = ['skills'];

export function apply(ctx) {
  for (const skill of readActiveSkills(process.env.ORDER_CHAT_DB)) {
    ctx.skills.register({
      name: skill.name,
      source: 'custom',
      provider: name,
      ...skill.config,
    });
  }
}
