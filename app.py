import cv2
import numpy as np
from flask import Flask, request, jsonify, render_template_string, send_file, send_from_directory, render_template
from flask_cors import CORS
import os
import json
import tempfile
import uuid
import sys
import shutil
import subprocess
from movement_evaluator import VideoPoseProcessor, MovementEvaluator


def optimize_mp4_for_mobile(video_path):
    """将 MP4 转为 yuv420p + faststart，提升 iOS/Android 浏览器兼容性。"""
    if not video_path or not os.path.exists(video_path):
        return False
    if os.path.getsize(video_path) < 1024:
        return False
    if shutil.which('ffmpeg') is None:
        return False

    tmp_path = video_path + '.mobile.mp4'
    try:
        subprocess.run(
            [
                'ffmpeg', '-y', '-i', video_path,
                '-c:v', 'libx264', '-profile:v', 'baseline', '-level', '3.0',
                '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
                '-an', tmp_path,
            ],
            check=True,
            capture_output=True,
            timeout=600,
        )
        shutil.move(tmp_path, video_path)
        return True
    except Exception as exc:
        print(f'[optimize_mp4_for_mobile] 跳过: {exc}')
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        return False

app = Flask(__name__)
CORS(app)  # 允许跨域请求

@app.route('/LearningPage')
def learning_page():
    return render_template('LearningPage.html')

@app.route('/video-library')
@app.route('/video-library.html')
def video_library():
    return render_template('video-library.html')

@app.route('/video-upload')
def video_upload():
    return render_template('video-upload.html')

@app.route('/progress')
def progress():
    return render_template('progress.html')

@app.route('/video-detail')
@app.route('/video-detail.html')
def video_detail():
    return render_template('video-detail.html')

@app.route('/manifest.json')
def manifest():
    response = send_from_directory('.', 'manifest.json')
    response.headers['Content-Type'] = 'application/manifest+json; charset=utf-8'
    return response

@app.route('/icon-192.png')
def icon192():
    return send_from_directory('.', 'icon-192.png')

@app.route('/icon-512.png')
def icon512():
    return send_from_directory('.', 'icon-512.png')

@app.route('/styles.css')
def legacy_styles():
    return send_from_directory('static', 'styles.css', mimetype='text/css')

@app.route('/script.js')
def legacy_script():
    return send_from_directory('static', 'script.js', mimetype='application/javascript')

@app.route('/sw.js')
def service_worker():
    response = send_from_directory('.', 'sw.js')
    response.headers['Content-Type'] = 'application/javascript; charset=utf-8'
    response.headers['Cache-Control'] = 'no-cache'
    response.headers['Service-Worker-Allowed'] = '/'
    return response

@app.route('/api/results/<session_id>/<filename>')
def get_result_image(session_id, filename):
    session_folder = os.path.join(app.config['UPLOAD_FOLDER'], session_id)
    return send_from_directory(session_folder, filename)

# 配置
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
RESULTS_FOLDER = os.path.join(BASE_DIR, 'results')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(RESULTS_FOLDER, exist_ok=True)

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 500 * 1024 * 1024  # 500MB


from flask import render_template

@app.route('/')
def home():
    return render_template('video-upload.html')
    return render_template_string(html_content)


@app.route('/api/upload', methods=['POST'])
def upload_videos():
    """上传标准视频和练习视频"""
    try:
        if 'standard_video' not in request.files or 'practice_video' not in request.files:
            return jsonify({'error': '请上传两个视频文件'}), 400

        standard_file = request.files['standard_video']
        practice_file = request.files['practice_video']
        exercise_type = request.form.get('exercise_type', 'dance')

        # 生成唯一会话 ID
        session_id = str(uuid.uuid4())
        session_folder = os.path.join(app.config['UPLOAD_FOLDER'], session_id)
        os.makedirs(session_folder, exist_ok=True)

        # 保存视频文件
        standard_path = os.path.join(session_folder, 'standard.mp4')
        practice_path = os.path.join(session_folder, 'practice.mp4')

        standard_file.save(standard_path)
        practice_file.save(practice_path)

        return jsonify({
            'success': True,
            'session_id': session_id,
            'message': '视频上传成功'
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/evaluate', methods=['POST'])
def evaluate_movement():
    """执行运动评估"""
    try:
        data = request.json
        session_id = data.get('session_id')
        exercise_type = data.get('exercise_type', 'dance')

        if not session_id:
            return jsonify({'error': '缺少会话ID'}), 400

        session_folder = os.path.join(app.config['UPLOAD_FOLDER'], session_id)
        standard_path = os.path.join(session_folder, 'standard.mp4')
        practice_path = os.path.join(session_folder, 'practice.mp4')

        if not os.path.exists(standard_path) or not os.path.exists(practice_path):
            return jsonify({'error': '视频文件不存在'}), 400

        # 处理标准视频
        print(f"处理标准视频: {standard_path}")
        std_processor = VideoPoseProcessor(model_complexity=1)
        std_data = std_processor.process_video(
            input_video_path=standard_path,
            output_json_path=os.path.join(session_folder, 'standard_pose_data.json')
        )
        std_processor.cleanup()

        # 处理用户视频
        print(f"处理用户视频: {practice_path}")
        usr_processor = VideoPoseProcessor(model_complexity=1)
        usr_data = usr_processor.process_video(
            input_video_path=practice_path,
            output_json_path=os.path.join(session_folder, 'user_pose_data.json')
        )
        usr_processor.cleanup()

        # 运动评估
        print("执行运动评估...")
        evaluator = MovementEvaluator(
            standard_data=std_data,
            user_data=usr_data,
            exercise_type=exercise_type
        )

        evaluation_results = evaluator.evaluate_movement()

        # 生成可视化图表
        viz_path = os.path.join(session_folder, 'comparison.png')
        evaluator.visualize_comparison(output_path=viz_path)

        # 生成改进建议
        improvement_suggestions = generate_improvement_suggestions(evaluation_results)

        # 构建前端所需的响应格式
        response_data = {
            'success': True,
            'overall_score': float(evaluation_results['overall_score']),
            'dimension_scores': {
                'standardization': {
                    'score': float(evaluation_results['dimension_scores']['standardization']),
                    'name': '动作规范性',
                    'description': '评估动作与标准动作的相似度'
                },
                'rhythm': {
                    'score': float(evaluation_results['dimension_scores']['rhythm']),
                    'name': '节奏匹配度',
                    'description': '评估动作节奏的同步性'
                },
                'fluency': {
                    'score': float(evaluation_results['dimension_scores']['fluency']),
                    'name': '动作流畅性',
                    'description': '评估动作的平滑度和连贯性'
                },
                'power': {
                    'score': float(evaluation_results['dimension_scores']['power']),
                    'name': '力量控制',
                    'description': '评估力量和速度的控制'
                }
            },
            'detailed_feedback': improvement_suggestions,
            'visualization_url': f'/api/results/{session_id}/comparison.png'
        }

        # 保存评估结果
        results_path = os.path.join(session_folder, 'evaluation_results.json')
        from flask import render_template


        return jsonify(response_data)

    except Exception as e:
        print(f"评估过程中发生错误: {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/analyze_frame', methods=['POST'])
def analyze_frame():
    """分析单张图片的姿态"""
    try:
        if 'reference_image' not in request.files or 'user_image' not in request.files:
            return jsonify({'error': '请上传参考图片和用户图片'}), 400

        reference_file = request.files['reference_image']
        user_file = request.files['user_image']
        exercise_type = request.form.get('exercise_type', 'dance')

        # 生成唯一会话ID
        session_id = str(uuid.uuid4())
        session_folder = os.path.join(app.config['UPLOAD_FOLDER'], session_id)
        os.makedirs(session_folder, exist_ok=True)

        # 保存图片文件
        reference_path = os.path.join(session_folder, 'reference.jpg')
        user_path = os.path.join(session_folder, 'user.jpg')

        reference_file.save(reference_path)
        user_file.save(user_path)

        # 处理参考图片
        print(f"处理参考图片: {reference_path}")
        reference_processor = VideoPoseProcessor(model_complexity=1)
        reference_data, _ = reference_processor.process_image(reference_path)
        reference_processor.cleanup()

        # 处理用户图片
        print(f"处理用户图片: {user_path}")
        user_processor = VideoPoseProcessor(model_complexity=1)
        user_data, _ = user_processor.process_image(user_path)
        user_processor.cleanup()

        if not reference_data:
            return jsonify({'error': '参考图片中未检测到姿态'}), 400

        if not user_data:
            return jsonify({'error': '用户图片中未检测到姿态'}), 400

        # 计算单帧姿态相似度
        similarity_score, details = calculate_frame_similarity(reference_data, user_data, exercise_type)

        # 生成改进建议
        improvement_suggestions = generate_frame_suggestions(similarity_score, details)

        # 构建响应
        response_data = {
            'success': True,
            'overall_score': float(similarity_score),
            'dimension_scores': {
                'pose_accuracy': {
                    'score': float(similarity_score),
                    'name': '姿势准确度',
                    'description': '评估与标准姿势的相似程度'
                },
                'joint_alignment': {
                    'score': float(details.get('alignment_score', similarity_score)),
                    'name': '关节对齐',
                    'description': '评估关键关节的对齐程度'
                },
                'body_symmetry': {
                    'score': float(details.get('symmetry_score', 80)),
                    'name': '身体对称性',
                    'description': '评估身体左右对称性'
                },
                'pose_confidence': {
                    'score': float(details.get('confidence_score', 85)),
                    'name': '姿势稳定度',
                    'description': '评估姿势的稳定和自信程度'
                }
            },
            'reference_pose': {
                'landmarks': reference_data
            },
            'user_pose': {
                'landmarks': user_data
            },
            'improvement_suggestions': improvement_suggestions,
            'details': details
        }

        # 保存结果
        results_path = os.path.join(session_folder, 'frame_analysis_results.json')
        with open(results_path, 'w', encoding='utf-8') as f:
            json.dump(response_data, f, indent=2, ensure_ascii=False)

        return jsonify(response_data)

    except Exception as e:
        print(f"图片分析过程中发生错误: {str(e)}")
        return jsonify({'error': str(e)}), 500


def calculate_frame_similarity(reference_pose, user_pose, exercise_type):
    """计算两帧图片的姿态相似度"""

    if not reference_pose or not user_pose:
        return 0.0, {}

    # 计算关键点位置误差
    total_error = 0
    valid_points = 0
    joint_errors = {}

    # 重要关节的索引（根据MediaPipe Pose模型）
    important_joints = {
        'left_shoulder': 11, 'right_shoulder': 12,
        'left_elbow': 13, 'right_elbow': 14,
        'left_wrist': 15, 'right_wrist': 16,
        'left_hip': 23, 'right_hip': 24,
        'left_knee': 25, 'right_knee': 26,
        'left_ankle': 27, 'right_ankle': 28
    }

    for joint_name, index in important_joints.items():
        if index < len(reference_pose) and index < len(user_pose):
            ref = reference_pose[index]
            usr = user_pose[index]

            if ref['visibility'] > 0.3 and usr['visibility'] > 0.3:
                # 计算归一化坐标的欧氏距离
                dx = ref['x'] - usr['x']
                dy = ref['y'] - usr['y']
                distance = np.sqrt(dx ** 2 + dy ** 2)

                total_error += distance
                valid_points += 1
                joint_errors[joint_name] = float(distance)

    if valid_points == 0:
        return 0.0, {}

    # 计算平均误差
    avg_error = total_error / valid_points

    # 将误差转换为分数（0-100分）
    # 误差越小分数越高，误差为0时100分，误差大于0.2时0分
    max_error = 0.2
    similarity_score = max(0, 100 - (avg_error / max_error * 100))

    # 计算对齐分数（躯干关键点的对齐程度）
    alignment_score = calculate_alignment_score(reference_pose, user_pose)

    # 计算对称分数（左右对称性）
    symmetry_score = calculate_symmetry_score(user_pose)

    # 计算置信度分数（姿态检测的置信度）
    confidence_score = calculate_confidence_score(user_pose)

    details = {
        'avg_error': float(avg_error),
        'valid_points': valid_points,
        'joint_errors': joint_errors,
        'alignment_score': float(alignment_score),
        'symmetry_score': float(symmetry_score),
        'confidence_score': float(confidence_score)
    }

    return similarity_score, details


def calculate_alignment_score(reference_pose, user_pose):
    """计算身体对齐分数"""

    # 检查躯干关键点（肩膀、髋部）
    torso_indices = [11, 12, 23, 24]  # 左肩、右肩、左髋、右髋
    total_error = 0
    count = 0

    for idx in torso_indices:
        if idx < len(reference_pose) and idx < len(user_pose):
            ref = reference_pose[idx]
            usr = user_pose[idx]

            if ref['visibility'] > 0.3 and usr['visibility'] > 0.3:
                # 计算垂直方向的对齐误差
                vertical_error = abs(ref['y'] - usr['y'])
                total_error += vertical_error
                count += 1

    if count == 0:
        return 50.0

    avg_error = total_error / count
    alignment_score = max(0, 100 - avg_error * 500)  # 转换为分数
    return alignment_score


def calculate_symmetry_score(pose):
    """计算身体对称性分数"""

    # 检查左右对称的关节
    symmetric_pairs = [
        (11, 12),  # 左右肩
        (13, 14),  # 左右肘
        (15, 16),  # 左右腕
        (23, 24),  # 左右髋
        (25, 26),  # 左右膝
        (27, 28)  # 左右踝
    ]

    total_error = 0
    count = 0

    for left_idx, right_idx in symmetric_pairs:
        if left_idx < len(pose) and right_idx < len(pose):
            left = pose[left_idx]
            right = pose[right_idx]

            if left['visibility'] > 0.3 and right['visibility'] > 0.3:
                # 计算高度差（对称性）
                height_error = abs(left['y'] - right['y'])
                total_error += height_error
                count += 1

    if count == 0:
        return 50.0

    avg_error = total_error / count
    symmetry_score = max(0, 100 - avg_error * 1000)  # 转换为分数
    return symmetry_score


def calculate_confidence_score(pose):
    """计算姿态检测的置信度分数"""

    if not pose:
        return 0.0

    total_visibility = 0
    count = 0

    for landmark in pose:
        if 'visibility' in landmark:
            total_visibility += landmark['visibility']
            count += 1

    if count == 0:
        return 0.0

    avg_visibility = total_visibility / count
    confidence_score = avg_visibility * 100
    return confidence_score


def generate_frame_suggestions(score, details):
    """生成图片分析的改进建议"""

    suggestions = []

    if score >= 90:
        suggestions.append("姿势非常标准！继续保持")
        suggestions.append("动作稳定，姿态优美")
    elif score >= 80:
        suggestions.append("姿势基本正确，注意细节调整")
        suggestions.append("保持身体直立，核心收紧")
    elif score >= 70:
        suggestions.append("需要调整姿势，参考标准动作")
        suggestions.append("注意关节对齐和身体对称")
    else:
        suggestions.append("姿势需要大量改进，建议从基础练习开始")
        suggestions.append("观看标准动作视频，模仿练习")

    # 根据关节误差给出具体建议
    if 'joint_errors' in details:
        joint_errors = details['joint_errors']

        # 找出误差最大的关节
        if joint_errors:
            worst_joint = max(joint_errors.items(), key=lambda x: x[1])
            joint_name, error = worst_joint

            # 根据关节类型给出建议
            if 'shoulder' in joint_name:
                suggestions.append(f"注意{joint_name.replace('_', ' ')}的位置，保持放松自然")
            elif 'elbow' in joint_name:
                suggestions.append(f"调整{joint_name.replace('_', ' ')}的角度，保持稳定")
            elif 'hip' in joint_name:
                suggestions.append(f"注意{joint_name.replace('_', ' ')}的平衡，保持水平")
            elif 'knee' in joint_name:
                suggestions.append(f"调整{joint_name.replace('_', ' ')}的弯曲程度")

    return suggestions


@app.route('/api/process_frame', methods=['POST'])
def process_frame():
    """接收摄像头帧，返回该帧的姿态关键点"""
    try:
        if 'frame' not in request.files:
            return jsonify({'error': '未收到帧数据'}), 400

        frame_file = request.files['frame']

        # 保存到临时文件（或直接在内存处理）
        with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as tmp:
            frame_file.save(tmp.name)
            tmp_path = tmp.name

        # 处理单帧（使用静态图片模式，提高检测精度）
        processor = VideoPoseProcessor(model_complexity=1)
        landmark_data, _ = processor.process_image(
            tmp_path,
            static_image_mode=True
        )
        processor.cleanup()

        # 删除临时文件
        os.unlink(tmp_path)

        if not landmark_data:
            return jsonify({'success': False, 'error': '未检测到人体姿态'}), 200  # 返回空姿态

        # 返回关键点数据（归一化坐标 + 可见度）
        return jsonify({
            'success': True,
            'landmarks': landmark_data
        })

    except Exception as e:
        print(f"处理帧失败: {e}")
        return jsonify({'error': str(e)}), 500

# 在VideoPoseProcessor类中添加process_image方法
# 修改movement_evaluator.py中的VideoPoseProcessor类
def process_image(self, image_path, output_image_path=None):
    """处理单张图片

    Args:
        image_path: 输入图片路径
        output_image_path: 输出标注图片路径（可选）

    Returns:
        tuple: (姿态数据, 标注后的图像)
    """
    import cv2

    # 读取图片
    image = cv2.imread(image_path)
    if image is None:
        raise ValueError(f"无法读取图片: {image_path}")

    # 调用process_frame处理单帧
    landmark_data, annotated_image = self.process_frame(image)

    # 保存标注图片
    if output_image_path:
        cv2.imwrite(output_image_path, annotated_image)

    return landmark_data, annotated_image


@app.route('/api/process_reference_video', methods=['POST'])
def process_reference_video():
    """处理参考视频，生成标注视频和姿态数据"""
    try:
        if 'reference_video' not in request.files:
            return jsonify({'error': '请上传参考视频文件'}), 400

        video_file = request.files['reference_video']
        if not video_file.filename:
            return jsonify({'error': '无效的视频文件'}), 400

        # 创建会话目录
        session_id = str(uuid.uuid4())
        session_folder = os.path.join(app.config['UPLOAD_FOLDER'], session_id)
        os.makedirs(session_folder, exist_ok=True)

        # 保存原始视频
        input_path = os.path.join(session_folder, 'reference_raw.mp4')
        video_file.save(input_path)

        # 输出路径
        annotated_path = os.path.join(session_folder, 'annotated_reference.mp4')
        json_path = os.path.join(session_folder, 'reference_pose_data.json')

        # 处理视频并生成标注视频 + 姿态数据
        processor = VideoPoseProcessor(model_complexity=1)
        pose_data = processor.process_video_with_annotation(
            input_video_path=input_path,
            output_video_path=annotated_path,
            output_json_path=json_path
        )
        # 获取 fps（可以从 processor 或直接从视频文件读取）
        cap = cv2.VideoCapture(input_path)
        fps = cap.get(cv2.CAP_PROP_FPS)
        cap.release()
        processor.cleanup()

        if not pose_data:
            return jsonify({'error': '视频中未检测到有效人体姿态'}), 400

        if not os.path.exists(annotated_path) or os.path.getsize(annotated_path) < 1024:
            return jsonify({'error': '标注视频生成失败，请换一个视频格式重试'}), 500

        optimize_mp4_for_mobile(annotated_path)

        # 使用相对路径，避免手机访问时 host 不一致
        annotated_url = f'/api/results/{session_id}/annotated_reference.mp4'
        pose_data_url = f'/api/results/{session_id}/reference_pose_data.json'

        return jsonify({
            'success': True,
            'session_id': session_id,
            'annotated_video_url': annotated_url,
            'pose_data_url': pose_data_url,
            'fps': fps,                     # 新增返回 fps
            'message': '参考视频处理完成'
        })

    except Exception as e:
        print(f"处理参考视频失败: {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/extract_pose', methods=['POST'])
def extract_pose():
    """提取单张图片的姿态，返回关键点和标注图片"""
    try:
        if 'image' not in request.files:
            return jsonify({'error': '请上传图片文件'}), 400

        image_file = request.files['image']

        # 生成唯一会话ID
        session_id = str(uuid.uuid4())
        session_folder = os.path.join(app.config['UPLOAD_FOLDER'], session_id)
        os.makedirs(session_folder, exist_ok=True)

        # 保存原始图片
        image_path = os.path.join(session_folder, 'input.jpg')
        image_file.save(image_path)

        # 标注图片输出路径
        annotated_path = os.path.join(session_folder, 'annotated.jpg')

        # 处理图片
        processor = VideoPoseProcessor(model_complexity=1)
        landmark_data, _ = processor.process_image(
            image_path,
            output_image_path=annotated_path,
            static_image_mode=True
        )

        if os.path.exists(annotated_path):
            print(f"标注图片已保存，大小: {os.path.getsize(annotated_path)} 字节")
            print(annotated_path)
        else:
            print("标注图片保存失败！")

        processor.cleanup()

        if not landmark_data:
            return jsonify({'error': '未检测到人体姿态'}), 400

        # 构建标注图片URL
        annotated_url = request.host_url.rstrip('/') + f'/api/results/{session_id}/annotated.jpg'

        return jsonify({
            'success': True,
            'landmarks': landmark_data,
            'annotated_image_url': annotated_url,
            'session_id': session_id
        })

    except Exception as e:
        print(f"姿态提取失败: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/compare_frame', methods=['POST'])
def compare_frame():
    """接收摄像头帧，与参考视频指定时间的帧进行姿态比对"""
    try:
        if 'frame' not in request.files:
            return jsonify({'error': '未收到帧数据'}), 400

        frame_file = request.files['frame']
        session_id = request.form.get('session_id')
        current_time = float(request.form.get('current_time', 0))
        fps = float(request.form.get('fps', 30))  # 前端传递fps，默认30

        if not session_id:
            return jsonify({'error': '缺少会话ID'}), 400

        # 保存临时帧文件
        with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as tmp:
            frame_file.save(tmp.name)
            tmp_path = tmp.name

        # 处理当前帧，获取姿态关键点
        processor = VideoPoseProcessor(model_complexity=1)
        landmark_data, _ = processor.process_image(tmp_path, static_image_mode=True)
        processor.cleanup()
        os.unlink(tmp_path)

        if not landmark_data:
            return jsonify({'success': False, 'error': '未检测到人体姿态'}), 200

        # 读取参考视频的姿态数据
        session_folder = os.path.join(app.config['UPLOAD_FOLDER'], session_id)
        pose_data_path = os.path.join(session_folder, 'reference_pose_data.json')
        if not os.path.exists(pose_data_path):
            return jsonify({'error': '参考视频姿态数据不存在'}), 404

        with open(pose_data_path, 'r', encoding='utf-8') as f:
            pose_data = json.load(f)  # 列表，每个元素含 'frame', 'landmarks', 'angles'

        # 根据时间找到最接近的帧
        best_match = None
        min_diff = float('inf')
        for frame in pose_data:
            time = frame['frame'] / fps
            diff = abs(time - current_time)
            if diff < min_diff:
                min_diff = diff
                best_match = frame

        if not best_match or not best_match.get('landmarks'):
            return jsonify({'success': False, 'error': '未找到匹配的参考帧'}), 200

        # 计算当前帧的关节角度
        # 重新创建一个processor实例来计算角度（因为之前的processor已cleanup）
        temp_processor = VideoPoseProcessor(model_complexity=1)
        current_angles = temp_processor.calculate_joint_angles(landmark_data)
        temp_processor.cleanup()

        ref_angles = best_match.get('angles', {})
        if not ref_angles:
            # 如果参考帧没有预计算角度，则实时计算
            ref_landmarks = best_match['landmarks']
            # 将landmarks转换为适合calculate_joint_angles的格式（需要包含pixel_x/pixel_y，但calculate_joint_angles使用pixel坐标）
            # 这里简化：假设landmarks包含pixel_x/pixel_y，否则需要转换
            # 由于后端保存的landmarks包含pixel_x/pixel_y，可以直接使用
            temp_processor2 = VideoPoseProcessor(model_complexity=1)
            ref_angles = temp_processor2.calculate_joint_angles(ref_landmarks)
            temp_processor2.cleanup()

        # 计算关节相似度
        joint_similarities = {}
        total_score = 0
        count = 0
        for joint, angle in current_angles.items():
            if joint in ref_angles:
                ref_angle = ref_angles[joint]
                deviation = abs(angle - ref_angle)
                similarity = max(0, 100 - deviation * 2)  # 每偏差1°扣2分
                joint_similarities[joint] = similarity
                total_score += similarity
                count += 1

        overall_score = total_score / count if count > 0 else 0

        # 简单计算对齐分数和平衡分数（可复用前端函数逻辑，此处简化）
        alignment = 50.0  # 占位，后续可完善
        balance = 50.0    # 占位

        # 打印匹配结果到控制台
        print(f"[COMPARE] session={session_id}, time={current_time:.2f}s -> frame={best_match['frame']}, score={overall_score:.2f}")
        print(landmark_data)
        # 构建响应
        response = {
            'success': True,
            'landmarks': landmark_data,  # 新增返回当前帧的 landmarks
            'overall_score': overall_score,
            'joint_similarities': joint_similarities,
            'current_angles': current_angles,
            'reference_angles': ref_angles,
            'alignment': alignment,
            'balance': balance,
            'accuracy': overall_score,
            'timing': overall_score * 0.8 + 10
        }
        return jsonify(response)

    except Exception as e:
        print(f"比较帧失败: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/results/<session_id>/<filename>')
def get_result_file(session_id, filename):
    """获取结果文件（图片/视频）"""
    try:
        # 使用绝对路径或确保相对路径正确
        session_folder = os.path.join(app.config['UPLOAD_FOLDER'], session_id)
        file_path = os.path.join(session_folder, filename)

        print(f"[get_result_file] 请求文件: {file_path}")

        if not os.path.exists(file_path):
            print(f"[get_result_file] 文件不存在: {file_path}")
            return jsonify({'error': '文件不存在'}), 404

        # 根据扩展名设置正确的 MIME 类型
        ext = filename.split('.')[-1].lower()
        mimetype = {
            'jpg': 'image/jpeg',
            'jpeg': 'image/jpeg',
            'png': 'image/png',
            'webp': 'image/webp',
            'mp4': 'video/mp4',
            'webm': 'video/webm',
            'avi': 'video/x-msvideo',
            'png': 'image/png'
        }.get(ext, 'application/octet-stream')

        return send_file(file_path, mimetype=mimetype, as_attachment=False, conditional=True)

    except Exception as e:
        print(f"[get_result_file] 错误: {str(e)}")
        return jsonify({'error': str(e)}), 500


def generate_improvement_suggestions(evaluation_results):
    """生成改进建议"""
    suggestions = []
    overall_score = evaluation_results['overall_score']

    # 根据综合得分给出总体评价
    if overall_score >= 90:
        suggestions.append({
            'type': 'good',
            'title': '优秀表现',
            'content': '您的动作非常标准，继续保持！'
        })
    elif overall_score >= 80:
        suggestions.append({
            'type': 'good',
            'title': '表现良好',
            'content': '动作基本标准，有一些细节可以改进'
        })
    elif overall_score >= 70:
        suggestions.append({
            'type': 'warning',
            'title': '需要改进',
            'content': '动作基本正确，但需要较多改进'
        })
    else:
        suggestions.append({
            'type': 'error',
            'title': '需要大量练习',
            'content': '建议从基础动作开始练习'
        })

    # 根据各维度得分给出具体建议
    dimension_scores = evaluation_results['dimension_scores']

    if dimension_scores['standardization'] < 80:
        suggestions.append({
            'type': 'warning',
            'title': '动作规范性',
            'content': '注意关节角度和身体姿态，参考标准动作调整'
        })

    if dimension_scores['rhythm'] < 80:
        suggestions.append({
            'type': 'warning',
            'title': '节奏匹配度',
            'content': '注意跟随音乐节奏，保持动作同步性'
        })

    if dimension_scores['fluency'] < 80:
        suggestions.append({
            'type': 'warning',
            'title': '动作流畅性',
            'content': '减少动作停顿，保持动作连贯平滑'
        })

    if dimension_scores['power'] < 80:
        suggestions.append({
            'type': 'warning',
            'title': '力量控制',
            'content': '注意控制动作力度，避免过大或过小'
        })

    # 从详细结果中提取具体的关节反馈
    standardization_details = evaluation_results['details']['standardization']
    if standardization_details:
        # 找出得分最低的关节
        worst_joints = sorted(standardization_details.items(),
                              key=lambda x: x[1]['score'])[:2]
        for joint, details in worst_joints:
            if details['score'] < 70:
                suggestions.append({
                    'type': 'error',
                    'title': f'{joint} 需要改进',
                    'content': f'该关节角度偏差较大 (RMSE: {details["rmse"]:.1f}°)，请特别注意'
                })

    return suggestions


@app.route('/api/history')
def get_history():
    """获取历史评估记录"""
    # 这里可以从数据库读取历史记录
    # 简化示例：返回模拟数据
    return jsonify({
        'success': True,
        'history': [
            {
                'id': 1,
                'practice_name': '舞蹈练习1',
                'standard_name': '标准舞蹈示范',
                'score': 85.5,
                'date': '2024-01-15 14:30',
                'feedback': [
                    {'type': 'good', 'title': '节奏感', 'content': '节奏把握良好'},
                    {'type': 'warning', 'title': '动作幅度', 'content': '可以加大动作幅度'}
                ]
            }
        ]
    })


if __name__ == '__main__':
    app.run(debug=True, port=5000, host='0.0.0.0')