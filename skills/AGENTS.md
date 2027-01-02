# skills/tests

- SKILL.md 只写通用原则，tests 里的 case 只写具体的问题，模型通过推理关联原则和具体的问题。
- 测试只执行受影响的 assert，以减少 token 消耗。
- block 用于做包含与否的对比验证。
