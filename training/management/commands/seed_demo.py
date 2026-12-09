import os

from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from training.models import Module, Quiz, SkillScore, Enrollment, Badge, Task, Notification, Certificate, Feedback

class Command(BaseCommand):
    help = 'Create or update the original SkillTrack demo accounts, modules and sample learning data.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--reset-passwords',
            action='store_true',
            help='Set the demo password for existing demo accounts as well as newly created accounts.',
        )

    def handle(self, *args, **options):
        User = get_user_model()
        demo_password = os.environ.get('DEMO_PASSWORD', '1234Demo!')
        users = [
            ('sohan','Hasanul','Islam Sohan','sohan232-35-583@diu.edu.bd','Employee','AI & Backend Engineering'),
            ('tanvir','Tanvir','Hossain','tanvir232-35-118@diu.edu.bd','Manager','Engineering Management'),
            ('shumaiya','Shumaiya','Shemu','shumaiya232-35-695@diu.edu.bd','HR','Human Resources & L&D'),
        ]
        for username, first, last, email, role, dept in users:
            u, created = User.objects.get_or_create(username=username, defaults={
                'first_name':first,'last_name':last,'email':email,'role':role,'department':dept,
                'progress_percent':78 if username=='sohan' else 88 if username=='tanvir' else 84,
                'marks':3450 if username=='sohan' else 3200 if username=='tanvir' else 2980,
            })
            if created:
                u.set_password(demo_password); u.save(update_fields=['password'])
            else:
                u.role=role; u.department=dept; u.save(update_fields=['role','department'])
                if options['reset_passwords']:
                    u.set_password(demo_password)
                    u.save(update_fields=['password'])
        modules = [
            ('M101','Spring Boot & Microservices 101','Backend Engineering','Intermediate','Build resilient microservices with Spring Boot 3, REST APIs, JPA/Hibernate, and Python AI service integration.',['Spring Boot','Backend']),
            ('M102','Applied AI & Data Analytics Mastery','Artificial Intelligence','Advanced','Design hybrid content-based and skill-gap recommendation models in Python with cold-start onboarding fallback.',['Data & AI Analysis','AI']),
            ('M103','PostgreSQL & ER Schema Essentials','Database Engineering','Beginner','Master relational database normalization, B-Tree indexing, and ER schema design.',['Database','SQL']),
            ('M104','Agile Leadership & DevOps Culture','Software Engineering','Beginner','Iterative Agile sprint planning, CI/CD pipelines, stakeholder feedback loops, and corporate compliance.',['Leadership & Agile','DevOps']),
            ('M999','Executive AI Architecture Masterclass','Executive Bonus','Advanced','Exclusive module covering multi-region AI system design and enterprise ERP integration.',['Project Mgmt','AI']),
        ]
        quiz_data = {
            'M101':[{'q':'Which annotation defines a REST controller in Spring Boot?','options':['@RestController','@ServiceBean','@EntityMapper'],'answer':0},{'q':'How can an AI engine connect to a backend?','options':['Via RESTful APIs','Manual CSV only','Telnet'],'answer':0}],
            'M102':[{'q':'What is a cold-start recommendation fallback?','options':['Popular beginner courses','Throw an error','Block login'],'answer':0},{'q':'Which metric can drive module ranking?','options':['Skill-gap delta','Random order','Alphabetical only'],'answer':0}],
            'M103':[{'q':'Which SQL constraint validates ratings between 1 and 5?','options':['CHECK (rating BETWEEN 1 AND 5)','UNIQUE (rating)','PRIMARY KEY'],'answer':0}],
            'M104':[{'q':'Which model supports iterative delivery?','options':['Agile','Waterfall only','Big bang'],'answer':0}],
            'M999':[{'q':'How can hidden learning content be unlocked?','options':['By earning milestone XP','By logging out','By resetting password'],'answer':0}],
        }
        for mid,title,cat,level,content,tags in modules:
            m,_=Module.objects.update_or_create(module_id=mid,defaults={'title':title,'category':cat,'level':level,'content':content,'tags_json':tags,'is_hidden_bonus':mid=='M999'})
            Quiz.objects.update_or_create(quiz_id='Q'+mid,module=m,defaults={'title':title+' Assessment','questions':quiz_data[mid],'total_questions':len(quiz_data[mid])})
        sohan=User.objects.get(username='sohan')
        # Demo team: Sohan reports to Tanvir, so the manager's team view has real data.
        sohan.manager=User.objects.filter(username='tanvir').first(); sohan.save(update_fields=['manager'])
        for skill,current,target in [('Communication',74,85),('Data & AI Analysis',48,90),('Leadership & Agile',88,90),('Spring Boot',85,90),('Project Mgmt',79,85)]:
            SkillScore.objects.update_or_create(user=sohan,skill_name=skill,defaults={'current_score':current,'target_score':target})
        for mid in ['M101','M102','M103','M104']:
            Enrollment.objects.get_or_create(user=sohan,module_id=mid,defaults={'status':'Completed' if mid in ['M101','M104'] else 'In Progress','progress':100 if mid in ['M101','M104'] else 50})
        for title in ['Fast Starter','Spring Boot Builder','AI Explorer']:
            Badge.objects.get_or_create(user=sohan,title=title)
        manager=User.objects.get(username='tanvir')
        task_rows = [
            ('T101','PostgreSQL Indexing Compliance Check','M103','2026-11-10','Overdue'),
            ('T102','AI & Machine Learning Webinar Workshop','M102','2026-12-05','In Progress'),
            ('T103','Effective Agile Communication Workshop','M104','2026-12-12','Pending'),
        ]
        for tid,title,mid,due,status in task_rows:
            Task.objects.get_or_create(task_id=tid,defaults={'title':title,'module_id':mid,'assigned_to':sohan,
                'assigned_by':manager,'deadline':due,'status':status,'description':'Complete the assigned training activity.'})
        Notification.objects.get_or_create(user=sohan,type='Recommendation',
            message='AI Mentor recommended Applied AI & Data Analytics Mastery based on your skill gap.')
        self.stdout.write(self.style.SUCCESS(
            'SkillTrack demo data is ready. Demo accounts use DEMO_PASSWORD '
            '(default: 1234Demo!) when created or when --reset-passwords is used.'
        ))
