from crewai import Agent, Process, Task, Crew
from crewai.project import CrewBase, agent, crew, task
from crewai.tools import basic_llm

@CrewBase()
class ResumeScreening:
    agents_config = "config/agent.yaml"
    task_config = "config/task.yaml"

    @agent
    def resume_screening_agent(self)-> Agent:
        return Agent(
            config=self.agents_config["interview_question_generator"],
            verbose=True,
            llm=basic_llm,
        )
    @task
    def resume_screening_task(self) -> Task:
        return Task (
            config=self.tasks_config["interview_question_task"],)
    @crew
    def crew(self):
        return Crew(
            agent=self.agents,
            task=self.task,
            process=Process.sequential,
            verbose=True,
        )
